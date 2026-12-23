# Modified by moneasoftware.com and hdsatelit.com, 2026
from .Screen import Screen

from Components.ActionMap import ActionMap
from Components.Language import language
from Components.config import config
from Components.Sources.List import List
from Components.Label import Label
from Components.Pixmap import Pixmap
from Components.language_cache import LANG_TEXT

def _cached(x):
	cod = config.osd.language.value
	if cod not in language.lang:
		# saved language is hidden (Components/Language.py, LIMBI_COMPLETE): texts of the language in which the menus are.
		cod = language.getLanguage()
	text = LANG_TEXT.get(cod, {}).get(x, "")
	return text + "\n<  >  ^  v    OK" if x == "T1" else text

from Screens.Rc import Rc

from Tools.Directories import resolveFilename, SCOPE_CURRENT_SKIN, SCOPE_LANGUAGE

from Tools.LoadPixmap import LoadPixmap

def LanguageEntryComponent(file, name, index):
	png = LoadPixmap(resolveFilename(SCOPE_CURRENT_SKIN, "countries/" + file + ".png"))
	if png == None:
		png = LoadPixmap(resolveFilename(SCOPE_CURRENT_SKIN, "countries/missing.png"))
	res = (index, name, png)
	return res

class LanguageSelection(Screen):
	def __init__(self, session):
		Screen.__init__(self, session)

		self.oldActiveLanguage = language.getActiveLanguage()
		self._inchis = False
		# Screen.doClose clears __dict__; callbacks keep this sign separately.
		self._viata = {"inchis": False}
		self._salvat = False
		self._confirmare = False
		self._lucrari = {}
		self._tinta = None
		self.onClose.append(self._incheiePregatirea)

		self.list = []
		self["languages"] = List(self.list)
		self["languages"].onSelectionChanged.append(self.changed)
		# HDSatelit: help text below the list (skin "description" widget), in the language of the selected row, like
		# the title (LANG_TEXT from Components/language_cache.py, changed in changed).
		self["description"] = Label(_cached("T1"))

		self.updateList()
		self.onLayoutFinish.append(self._aseazaGrila)
		self.onLayoutFinish.append(self.selectActiveLanguage)

		self["actions"] = ActionMap(["OkCancelActions"], 
		{
			"ok": self.save,
			"cancel": self.cancel,
		}, -1)

	def _aseazaGrila(self):
		for converter in self["languages"].downstream_elements:
			if hasattr(converter, "_fitRows"):
				converter._fitRows()

	def selectActiveLanguage(self):
		activeLanguage = language.getActiveLanguage()
		pos = 0
		for x in self.list:
			if x[0] == activeLanguage:
				self["languages"].index = pos
				break
			pos += 1

	def save(self):
		if self._inchis or self._salvat or self._confirmare:
			return
		if not self["languages"].getCurrent():
			return
		self._confirmare = True
		# Revalidating a selection left on screen for a long time, without waiting on the UI.
		self._pregatesteLimba(revalideaza=True)

	def _pregatesteLimba(self, revalideaza=False):
		if self._inchis or self._salvat:
			return
		# After OK, a new selection may have an old preparation already expired.
		revalideaza = revalideaza or self._confirmare
		curent = self["languages"].getCurrent()
		if not curent:
			return
		cod = curent[0]
		from Components.Language import LIMBA_REZERVA
		activ = cod if cod in language.lang else (LIMBA_REZERVA if LIMBA_REZERVA in language.lang else
			(language.langlist[0] if language.langlist else LIMBA_REZERVA))
		date = language.toate.get(activ)
		cheie = (activ, (resolveFilename(SCOPE_LANGUAGE, ""), date[1] if date else "en"))
		self._tinta = cheie
		lucrare = self._lucrari.get(cheie)
		if lucrare is not None and (not revalideaza or not lucrare["gata"]):
			self._continuaPregatirea(cheie, lucrare)
			return
		lucrare = {"gata": False, "eroare": None}
		self._lucrari[cheie] = lucrare
		try:
			from Tools import HdsLocaleCompat
			pregateste = getattr(HdsLocaleCompat, "pregateste", None)
			if not callable(pregateste):
				raise RuntimeError("API pregateste indisponibil")
			semnal = pregateste("enigma2", cheie[1][0], languages=[cheie[1][1]])
			if semnal is None:
				raise RuntimeError("pregatirea catalogului nu a pornit")
			def asteapta():
				import gettext
				semnal.wait()
				# Event means termination, including error/invalidate. We consume the result via
				# the gettext API on the worker, never through waiting or I/O on the UI.
				catalog = gettext.translation("enigma2", cheie[1][0], languages=[cheie[1][1]])
				return (cheie[0], cheie[1], catalog)
			from twisted.internet.threads import deferToThread
			viata = self._viata
			def gata(catalog):
				if viata["inchis"]:
					return
				lucrare["catalog"] = catalog
				lucrare["gata"] = True
				self._continuaPregatirea(cheie, lucrare)
			def esec(eroare):
				if viata["inchis"]:
					return
				lucrare["gata"] = True
				lucrare["eroare"] = eroare.value
				self._continuaPregatirea(cheie, lucrare)
			deferToThread(asteapta).addCallbacks(gata, esec)
		except Exception as eroare:
			lucrare["gata"] = True
			lucrare["eroare"] = eroare
			self._continuaPregatirea(cheie, lucrare)

	def _continuaPregatirea(self, cheie, lucrare):
		if (self._inchis or self._salvat or self._tinta != cheie or
			self._lucrari.get(cheie) is not lucrare or not lucrare["gata"] or not self._confirmare):
			return
		self._confirmare = False
		catalog = lucrare.get("catalog")
		if lucrare["eroare"] is None and (type(catalog) is not tuple or len(catalog) != 3 or catalog[:2] != cheie):
			lucrare["eroare"] = ValueError("rezultatul pregatirii nu corespunde limbii")
		if lucrare["eroare"] is not None:
			print("[LanguageSelection] pregatirea catalogului: %r" % (lucrare["eroare"],))
			from Screens.MessageBox import MessageBox
			self.session.open(MessageBox, _("Nu am putut pregăti limba aleasă. Încearcă din nou."),
				type=MessageBox.TYPE_ERROR)
			return
		self._catalogPregatit = catalog
		self._salveazaPregatit()

	def _salveazaPregatit(self):
		cod = self["languages"].getCurrent()[0]
		viata, session = self._viata, self.session
		if cod not in language.lang:
			from Components.Language import limbiPeStick
			from Screens.MessageBox import MessageBox
			if not limbiPeStick():
				# language from the feed (small image): saved like any other, menus remain in English until it arrives, and
				# the receiver downloads and installs it automatically, without asking (Components/HdsLimbaRestaurare.py).
				if not self.run() or viata["inchis"]:
					return
				from Components import HdsLimbaRestaurare
				try:
					HdsLimbaRestaurare.cereAcum(session, spus=True)
				except Exception as e:
					print("[LanguageSelection] descarcarea limbii: %r" % (e,))
				date = language.toate.get(cod)
				nume = (date and _cached("%s_%s" % date[1:3])) or (date[0] if date else cod)
				session.openWithCallback(lambda *args: None if viata["inchis"] else self.close(), MessageBox,
					HdsLimbaRestaurare.textSeDescarca(nume), type=MessageBox.TYPE_INFO, timeout=10)
				return
			def raspuns(da):
				if da and not viata["inchis"]:
					from Screens.HdsParteaDoua import HdsParteaDoua
					session.openWithCallback(lambda *args: None if viata["inchis"] else self._dupaInstalareaLimbii(cod), HdsParteaDoua)
			session.openWithCallback(raspuns, MessageBox,
				_("Limba aleasa lipseste din baza. Deschid instalarea limbilor pe stick?"),
				type=MessageBox.TYPE_YESNO, default=False)
			return
		if self.run() and not viata["inchis"]:
			self.close()

	def _dupaInstalareaLimbii(self, cod):
		self.updateList()
		if cod in language.lang:
			for i, x in enumerate(self.list):
				if x[0] == cod:
					self["languages"].index = i
					self.save()
					return

	def cancel(self):
		# HDSatelit: EXIT cancels the saved language too: moving the cursor changes it only in memory (run, justlocal),
		# so without this, the language the cursor was on last was written on enigma2 exit and came back on next boot.
		self._incheiePregatirea()
		self.close()

	def _incheiePregatirea(self):
		self._viata["inchis"] = True
		self._inchis = True
		self._confirmare = False
		self._tinta = None
		self._lucrari.clear()
		self._catalogPregatit = None
		if not self._salvat:
			config.osd.language.cancel()
			# Preview only changes config in memory, not the active catalog.
			if language.getActiveLanguage() != self.oldActiveLanguage:
				language.activateLanguage(self.oldActiveLanguage)

	def run(self, justlocal = False):
		print("updating language...")
		lang = self["languages"].getCurrent()[0]
		config.osd.language.value = lang
		self.setTitle(_cached("T2"))
		
		if justlocal:
			return
		if self._salvat:
			return
		self._salvat = True

		viata, session = self._viata, self.session
		try:
			language.activateLanguage(lang, catalogPregatit=self._catalogPregatit)
		except Exception as eroare:
			if not viata["inchis"]:
				self._salvat = False
				config.osd.language.cancel()
				print("[LanguageSelection] activarea catalogului: %r" % (eroare,))
				from Screens.MessageBox import MessageBox
				session.open(MessageBox, _("Nu am putut pregăti limba aleasă. Încearcă din nou."),
					type=MessageBox.TYPE_ERROR)
			return False
		config.osd.language.save()
		config.misc.languageselected.value = 0
		config.misc.languageselected.save()
		# like a web page (limba_interfata_web): the choice remains even after a shutdown without a clean exit.
		from Components.config import configfile
		configfile.save()
		if lang in language.lang:
			from Components import HdsLimbaRestaurare
			HdsLimbaRestaurare.cereAcum(session, spus=True)
		print("ok")
		return True

	def updateList(self, reciteste=True):
		first_time = not self.list

		if reciteste:
			self._inventarLimbi = language.getLanguageList(suplimentare=True)
			from Components.Language import etichetaFaraCatalog
			self._etichetaLipsa = etichetaFaraCatalog()
		languageList = self._inventarLimbi
		if not languageList: # no language available => display only english
			list = [ LanguageEntryComponent("en", _cached("en_EN"), "en_EN") ]
		else:
			eticheta = self._etichetaLipsa
			list = [LanguageEntryComponent(file=x[1][2].lower(),
				name=(_cached("%s_%s" % x[1][1:3]) or x[1][0]) +
				(" " + eticheta if x[0] not in language.lang else ""), index=x[0]) for x in languageList]
		self.list = list

		#list.sort(key=lambda x: x[1][7])

		print("updateList")
		if first_time:
			self["languages"].list = list
		else:
			self["languages"].updateList(list)
		print("done")

	def changed(self):
		if not self["languages"].getCurrent() or self._inchis:
			return
		self.run(justlocal = True)
		self.updateList(reciteste=False)
		self["description"].setText(_cached("T1"))
		self._pregatesteLimba()

class LanguageWizard(LanguageSelection, Rc):
	def __init__(self, session):
		LanguageSelection.__init__(self, session)
		Rc.__init__(self)
		self.onLayoutFinish.append(self.selectKeys)
				
		self["wizard"] = Pixmap()
		self["text"] = Label()
		# HDSatelit: in the assistant, the help is the top text (setText), not the bottom row.
		self["description"].setText("")
		self.setText()
		
	def selectKeys(self):
		self.clearSelectedKeys()
		self.selectKey("UP")
		self.selectKey("DOWN")
		self.selectKey("LEFT")
		self.selectKey("RIGHT")
		
	def changed(self):
		if not self["languages"].getCurrent() or self._inchis:
			return
		self.run(justlocal = True)
		self.updateList(reciteste=False)
		self.setText()
		self._pregatesteLimba()
		
	def setText(self):
		
		self["text"].setText(_cached("T1"))
