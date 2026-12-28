# Modified by moneasoftware.com and hdsatelit.com, 2026
from .Screen import Screen

from Components.ActionMap import ActionMap
from Components.Language import language
from Components.config import config
from Components.Sources.List import List
from Components.Label import Label
from Components.Pixmap import Pixmap
from Components.language_cache import LANG_TEXT
from Components.HdsMedia import cheieSortare

# LMB2812A (Eduard, 28.12.2026 16:44): every language is written with its own name, whatever the language of the menus, so anyone finds his own.
# The names are never translated; the first start, the screen in the settings and the web page (limba_interfata_web.py) all take them from here.
NUME = {
	"ro_RO": "Română", "en_EN": "English", "de_DE": "Deutsch", "fr_FR": "Français", "es_ES": "Español", "it_IT": "Italiano", "hu_HU": "Magyar",
	"cs_CZ": "Čeština", "pl_PL": "Polski", "pt_PT": "Português", "nl_NL": "Nederlands", "ru_RU": "Русский", "tr_TR": "Türkçe", "sk_SK": "Slovenčina",
	"hr_HR": "Hrvatski", "sr_YU": "Srpski", "sl_SI": "Slovenščina", "el_GR": "Ελληνικά", "sv_SE": "Svenska", "da_DK": "Dansk", "no_NO": "Norsk",
	"fi_FI": "Suomi", "et_EE": "Eesti", "lt_LT": "Lietuvių", "lv_LV": "Latviešu", "ca_AD": "Català", "is_IS": "Íslenska", "fy_x-FY": "Frysk",
	"uk_UA": "Українська", "ar_AE": "العربية", "uz_UZ": "O‘zbekcha", "sq_AL": "Shqip", "bg_BG": "Български", "ka_GE": "ქართული", "zh_CN": "中文",
	"ur_PK": "اردو"}


def inOrdine(coduri, prima=None):
	"""`prima` first, then the others in the order of their own names: the Latin ones, then the Greek, the Cyrillic and the other alphabets."""
	return sorted(coduri, key=lambda cod: (cod != prima, cheieSortare(NUME.get(cod, cod))))


def _text(x):
	"""A text of this screen (T1 = the help, T2 = the title) in the language of the menus: English until a language is chosen."""
	texte = LANG_TEXT.get(language.getLanguage()) or LANG_TEXT.get("en_EN", {})
	return texte.get(x, "")

from Screens.Rc import Rc

from Tools.Directories import resolveFilename, SCOPE_CURRENT_SKIN, SCOPE_LANGUAGE

from Tools.LoadPixmap import LoadPixmap

def LanguageEntryComponent(file, name, index, eticheta=""):
	png = LoadPixmap(resolveFilename(SCOPE_CURRENT_SKIN, "countries/" + file + ".png"))
	if png == None:
		png = LoadPixmap(resolveFilename(SCOPE_CURRENT_SKIN, "countries/missing.png"))
	# the first three for the lists of other themes, the last three for the cells of Components/Converter/HdsLanguageGrid.py: each begins with the
	# left-to-right mark, so the Arabic names too stand next to their flag, not at the other end of the cell
	cu = lambda text: "\u200e" + text if text else ""
	return (index, name + (" " + eticheta if eticheta else ""), png, cu("" if eticheta else name), cu(eticheta and name), cu(eticheta))

class LanguageSelection(Screen):
	def __init__(self, session):
		Screen.__init__(self, session)

		self.oldActiveLanguage = language.getActiveLanguage()
		self._viataLimbi = {"inchis": False, "deschis": False}
		viata = self._viataLimbi
		self.onClose.append(lambda: viata.update(inchis=True))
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
		self["description"] = Label(_text("T1"))
		self["key_blue"] = Label(_("Limbi instalate"))

		self.updateList()
		self.onLayoutFinish.append(lambda: self.setTitle(_text("T2")))
		self.onLayoutFinish.append(self._aseazaGrila)
		self.onLayoutFinish.append(self.selectActiveLanguage)

		self["actions"] = ActionMap(["OkCancelActions", "ColorActions"],
		{
			"ok": self.save,
			"cancel": self.cancel,
			"blue": self.limbiInstalate,
		}, -1)
		# before the list itself: up and down stay in their column
		self["sageti"] = ActionMap(["DirectionActions"], dict((d + r, lambda d=d: self._sageata(d))
			for d in ("up", "down", "left", "right") for r in ("", "Repeated")), -2)

	def _sageata(self, directie):
		for converter in self["languages"].downstream_elements:
			coloane = getattr(converter, "coloane", 0)
			index = self["languages"].index
			if coloane and self.list and index is not None:
				from Components.Converter.HdsLanguageGrid import muta
				self["languages"].index = muta(index, directie, coloane, len(self.list))
				return 1
		return 0          # a theme with its own list: the arrows go to it, as before

	def primaLimba(self):
		"""The language that stands first and is marked when the screen opens."""
		return language.getActiveLanguage()

	def limbiInstalate(self):
		viata = self._viataLimbi
		if viata["inchis"] or viata["deschis"] or getattr(self, "_confirmare", False):
			return
		from Screens.HdsLimbiFeedSetup import deschideLimbi
		viata["deschis"] = True
		curent = self["languages"].getCurrent()
		cod = curent[0] if curent else None
		def inapoi(*args):
			if viata["inchis"]:
				return
			viata["deschis"] = False
			self.updateList()
			for i, rand in enumerate(self.list):
				if rand[0] == cod:
					self["languages"].index = i
					break
		try:
			deschideLimbi(self.session, inapoi)
		except Exception:
			viata["deschis"] = False
			raise

	def _aseazaGrila(self):
		for converter in self["languages"].downstream_elements:
			if hasattr(converter, "_fitRows"):
				converter._fitRows()

	def selectActiveLanguage(self):
		activeLanguage = self.primaLimba()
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
			print("[LanguageSelection] catalog preparation: %r" % (lucrare["eroare"],))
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
					print("[LanguageSelection] language download: %r" % (e,))
				date = language.toate.get(cod)
				nume = NUME.get(cod) or (date[0] if date else cod)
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
			if language.getActiveLanguage() != self.oldActiveLanguage:
				language.activateLanguage(self.oldActiveLanguage)

	def run(self):
		if self._salvat:
			return
		print("updating language...")
		lang = self["languages"].getCurrent()[0]
		config.osd.language.value = lang
		self._salvat = True

		viata, session = self._viata, self.session
		try:
			language.activateLanguage(lang, catalogPregatit=self._catalogPregatit)
		except Exception as eroare:
			if not viata["inchis"]:
				self._salvat = False
				config.osd.language.cancel()
				print("[LanguageSelection] catalog activation: %r" % (eroare,))
				from Screens.MessageBox import MessageBox
				session.open(MessageBox, _("Nu am putut pregăti limba aleasă. Încearcă din nou."),
					type=MessageBox.TYPE_ERROR)
			return False
		config.osd.language.save()
		config.misc.languageselected.value = 0
		config.misc.languageselected.save()
		# like a web page (limba_interfata_web): the choice remains even after a shutdown without a clean exit.
		from Components.config import configfile
		getattr(configfile, "saveInBackground", configfile.save)()
		if lang in language.lang:
			from Components import HdsLimbaRestaurare
			HdsLimbaRestaurare.cereAcum(session, spus=True)
		print("ok")
		return True

	def updateList(self):
		from Components.Language import etichetaFaraCatalog
		limbi = dict(language.getLanguageList(suplimentare=True)) or {"en_EN": ("English", "en", "EN")}  # no language available: only English
		eticheta = etichetaFaraCatalog()
		first_time = not self.list
		self.list = [LanguageEntryComponent(limbi[cod][2].lower(), NUME.get(cod) or limbi[cod][0], cod,
			"" if cod in language.lang or not language.lang else eticheta) for cod in inOrdine(limbi, self.primaLimba())]
		if first_time:
			self["languages"].list = self.list
		else:
			self["languages"].updateList(self.list)

	def changed(self):
		if self["languages"].getCurrent() and not self._inchis:
			self._pregatesteLimba()


class AlegeLimba(LanguageSelection):
	"""The same screen for the first start (Screens/HdsStartWizard.py): gives back the code of the chosen language, or None, and changes nothing itself."""
	def __init__(self, session, cod):
		self._cod = cod
		LanguageSelection.__init__(self, session)
		self.skinName = "LanguageSelection"
		self["key_blue"].setText("")

	def primaLimba(self):
		return self._cod

	def limbiInstalate(self):
		"""Nothing to delete yet: the list of installed languages is only in the settings."""

	def changed(self):
		pass

	def save(self):
		curent = self["languages"].getCurrent()
		if curent:
			self.close(curent[0])

	def cancel(self):
		self.close(None)

	def _incheiePregatirea(self):
		self._inchis = True


class LanguageWizard(LanguageSelection, Rc):
	def __init__(self, session):
		LanguageSelection.__init__(self, session)
		Rc.__init__(self)
		self.onLayoutFinish.append(self.selectKeys)
				
		self["wizard"] = Pixmap()
		self["text"] = Label()
		# HDSatelit: in the assistant, the help is the top text, not the bottom row.
		self["description"].setText("")
		self["key_blue"].setText("")
		self["text"].setText(_text("T1"))

	def limbiInstalate(self):
		"""The first start has nothing to delete yet: the list of installed languages is only in the settings."""

	def selectKeys(self):
		self.clearSelectedKeys()
		self.selectKey("UP")
		self.selectKey("DOWN")
		self.selectKey("LEFT")
		self.selectKey("RIGHT")
