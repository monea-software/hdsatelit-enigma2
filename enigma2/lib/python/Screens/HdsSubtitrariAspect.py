# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSubtitrariAspect (screen) - "Subtitle appearance": style of TEXT subtitle letters (teletext, files, and text
# read from DVB subtitles). DVB subtitles as images remain as the station sends them. Rows,
# grouped: a ready-made style; letters (font, weight, size, color); outline (thickness, color); shadow (yes/no, color,
# direction, distance, soft or hard); background (none, per row, a box; color, opacity); layout (height relative to
# the bottom edge, distance between rows); DVB subtitles (image scaling: clear or OCR, only those that work; help text
# says what it does when the cursor is on it) and, with OCR chosen or requested by subtitle translation
# (HdsOcrSubtitrari.esteOcrPornit), the "Text recognition" counter: how many pages were read as text and how many remained images; on the row, help says why (too late, uncertain text,
# no model ...) and average time, and OK resets the counter to zero. At the same time, the "Recognition languages"
# row ("8 in image, 2 downloaded"): OK opens the language list (Screens/HdsOcrLimbi.py), from where a model is
# downloaded, stopped, or deleted. The counter and number of languages refresh at CONTOR_MS while the screen is
# open. Rows that have no effect (shadow color when shadow is off, background color without background,
# outline color without outline, counter and languages without OCR) are not shown.
#
# Preview: a sample sentence drawn by eSubtitleWidget (the same code that draws subtitles), full-screen,
# over the current image, exactly where and how subtitles will appear. Settings are saved to
# eSubtitleWidget on every change (notifications in Components/HdsSubtitrariAspect.py), and eSubtitleWidget
# redraws the text on screen automatically; on Cancel, values are reverted and saved once.
# Yellow: a light sample background (half white, half gray) behind the sentence, for when no channel is
# working or the image is dark: it shows the row shadow, outline, and background.
#
# The HDSatelit skin is not touched: the screen uses its own skin here, generated at opening based on screen
# size (1920x1080 or 1280x720), because the sample sentence must cover the whole screen, like subtitles.
# The same options are in the web interface, /subtitles page (Plugins/Extensions/HdsWebControl/subtitrari_web.py).

from __future__ import absolute_import

from enigma import getDesktop, eSubtitleWidget, eTimer

from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.config import configfile, getConfigListEntry, ConfigNothing, ConfigSelection, ConfigBoolean
from Components.GUIComponent import GUIComponent
from Components.Label import Label
from Components.Sources.StaticText import StaticText

from Components import HdsSubtitrariAspect as sa

# 8 list rows, so that two rows of help fit under it (note about DVB enlargement)
RANDURI_VIZIBILE = 8
# how often OCR counter refreshes while screen is open
CONTOR_MS = 2000


def _ocr():
	"""Components.HdsOcrSubtitrari, or None (module missing or not loading: screen works without counter)"""
	try:
		from Components import HdsOcrSubtitrari
		return HdsOcrSubtitrari
	except Exception:
		return None


def _ocrLucreaza(ocr, setari):
	"""DVB page OCR is working: chosen at "DVB subtitle enlargement" or requested by subtitle translation
	(Components/HdsOcrSubtitrari.esteOcrPornit); without function (old module), only enlargement choice"""
	if setari.hds_marire_dvb.value == "ocr":
		return True
	f = getattr(ocr, "esteOcrPornit", None)
	try:
		return bool(f()) if f is not None else False
	except Exception:
		return False


def _modeleOcr():
	"""Components.HdsOcrModele, or None (without it language row is not shown)"""
	try:
		from Components import HdsOcrModele
		return HdsOcrModele
	except Exception:
		return None


class ProbaSubtitrare(GUIComponent):
	"""The real eSubtitleWidget, with test sentence kept on screen."""
	GUI_WIDGET = eSubtitleWidget

	def __init__(self):
		GUIComponent.__init__(self)
		self.text = u""

	def arata(self, text=None):
		if text is not None:
			self.text = text
		if self.instance is not None and hasattr(self.instance, "showSample"):
			self.instance.showSample(self.text)


def _skin(latime, inaltime):
	def x(v):
		return int(round(v * latime / 1920.0))

	def y(v):
		return int(round(v * inaltime / 1080.0))

	def f(v):
		return max(12, int(round(v * inaltime / 1080.0)))

	panou = "#10141a22"
	butoane = []
	for i, (nume, culoare) in enumerate((("key_red", "#9f1313"), ("key_green", "#1f771f"), ("key_yellow", "#a08000"),
			("key_blue", "#18188b"))):
		butoane.append('<widget source="%s" render="Label" position="%d,%d" size="%d,%d" zPosition="5" font="Regular;%d" '
			'halign="center" valign="center" foregroundColor="#00ffffff" backgroundColor="%s" transparent="0" />'
			% (nume, x(390 + i * 288), y(590), x(276), y(46), f(22), culoare))
	return """
	<screen name="HdsSubtitrariAspect" position="0,0" size="%(l)d,%(h)d" flags="wfNoBorder" backgroundColor="#ff000000" title="Aspectul subtitrărilor">
		<widget name="fundal_deschis" position="0,%(fy)d" size="%(fl)d,%(fh)d" backgroundColor="#00e8e8e8" zPosition="1" />
		<widget name="fundal_mediu" position="%(fl)d,%(fy)d" size="%(fl2)d,%(fh)d" backgroundColor="#00708090" zPosition="1" />
		<widget name="proba" position="0,0" size="%(l)d,%(h)d" zPosition="2" transparent="1" />
		<eLabel position="%(px)d,%(py)d" size="%(pl)d,%(ph)d" backgroundColor="%(panou)s" zPosition="3" />
		<widget source="Title" render="Label" position="%(cx)d,%(ty)d" size="%(cl)d,%(th)d" font="Regular;%(tf)d" foregroundColor="#00ffffff" backgroundColor="%(panou)s" transparent="1" valign="center" zPosition="4" />
		<widget name="config" position="%(cx)d,%(ly)d" size="%(cl)d,%(lh)d" itemHeight="%(ih)d" font="Regular;%(lf)d" secondfont="Regular;%(vf)d" scrollbarMode="showOnDemand" backgroundColor="%(panou)s" zPosition="4" />
		<widget source="ajutor" render="Label" position="%(cx)d,%(ay)d" size="%(cl)d,%(ah)d" font="Regular;%(af)d" foregroundColor="#00d0d8e0" backgroundColor="%(panou)s" transparent="1" valign="center" zPosition="4" />
		%(butoane)s
	</screen>""" % {
		"l": latime, "h": inaltime,
		"fy": y(660), "fh": inaltime - y(660), "fl": latime // 2, "fl2": latime - latime // 2,
		"px": x(360), "py": y(36), "pl": x(1200), "ph": y(614), "panou": panou,
		"cx": x(390), "cl": x(1140),
		"ty": y(44), "th": y(52), "tf": f(34),
		"ly": y(100), "lh": y(RANDURI_VIZIBILE * 48), "ih": y(48), "lf": f(27), "vf": f(25),
		"ay": y(490), "ah": y(94), "af": f(21),
		"butoane": "\n\t\t".join(butoane),
	}


class HdsSubtitrariAspect(Screen, ConfigListScreen):
	def __init__(self, session):
		marime = getDesktop(0).size()
		self.skin = _skin(marime.width(), marime.height())
		Screen.__init__(self, session)
		self.setTitle(_("Aspectul subtitrărilor"))
		self.setari = sa.initConfig()
		sa.reimprospateazaFonturi()
		ConfigListScreen.__init__(self, [], session=session)
		self._toate = sa.elemente(self.setari)
		self._toateReglaje = False

		self["proba"] = ProbaSubtitrare()
		self["fundal_deschis"] = Label("")
		self["fundal_mediu"] = Label("")
		self._fundalProba = False
		self["ajutor"] = StaticText(self._textAjutor())
		self["key_red"] = StaticText(_("Cancel"))
		self["key_green"] = StaticText(_("Save"))
		self["key_yellow"] = StaticText(u"")
		self["key_blue"] = StaticText(_("Valori implicite"))

		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.lista,
			"cancel": self.anuleaza,
			"red": self.anuleaza,
			"green": self.salveaza,
			"yellow": self.schimbaFundalProba,
			"blue": self.valoriImplicite,
		}, -2)

		# ready-made style: not a saved setting, shows which style fits current settings
		self.stil = ConfigSelection(choices=sa.textStiluri(), default=sa.PERSONALIZAT)
		self.stil.value = sa.stilCurent()
		self._inStil = False
		self.stil.addNotifier(self._stilAles, initial_call=False)
		# Switching changes only the list, without saving or changing adjustments.
		self.vedere = ConfigSelection(choices=[("vedere", "")], default="vedere")
		# OCR counter: a read-only row (a single choice, counter text), refreshed by a clock
		self.contorOcr = ConfigSelection(choices=[("contor", self._textContor())], default="contor")
		# OCR languages: a read-only row ("8 in image, 2 downloaded"); OK opens their list
		self.limbiOcr = ConfigSelection(choices=[("limbi", self._textLimbi())], default="limbi")
		self._ceasContor = eTimer()
		self._ceasContor.callback.append(self._improspateazaContor)
		# rows that appear and disappear after shadow, background, outline and DVB enlargement (counter only with OCR)
		for cheie in ("umbra", "fundal", "contur", "marire_dvb"):
			sa.element(cheie, self.setari).addNotifier(self._randuriSchimbate, initial_call=False)
		for e in self._toate:
			e.addNotifier(self._setareSchimbata, initial_call=False)
		self._ultimul = 0
		self._facLista()
		self["config"].onSelectionChanged.append(self._sariPesteTitlu)
		self.onLayoutFinish.append(self._pornit)
		self.onClose.append(self._inchis)

	# ------------------------------------------------------------------ rows
	def _randuri(self):
		s = self.setari
		titlu = lambda text: getConfigListEntry(text, ConfigNothing())
		lista = [getConfigListEntry(_("Stil gata făcut"), self.stil)]
		lista.append(titlu(_("LITERELE")))
		lista.append(getConfigListEntry(_("Fontul"), s.hds_stil_font))
		lista.append(getConfigListEntry(_("Grosimea literelor"), s.hds_grosime))
		lista.append(getConfigListEntry(_("Mărimea literelor"), s.hds_marime))
		lista.append(getConfigListEntry(_("Culoarea literelor"), s.hds_culoare))
		lista.append(titlu(_("CONTURUL")))
		lista.append(getConfigListEntry(_("Conturul literelor"), s.hds_contur))
		if s.hds_contur.value != "fara":
			lista.append(getConfigListEntry(_("Culoarea conturului"), s.hds_culoare_contur))
		lista.append(titlu(_("UMBRA")))
		lista.append(getConfigListEntry(_("Umbră sub litere"), s.hds_umbra))
		if s.hds_umbra.value:
			lista.append(getConfigListEntry(_("Culoarea umbrei"), s.hds_culoare_umbra))
			lista.append(getConfigListEntry(_("Direcția umbrei"), s.hds_directie_umbra))
			lista.append(getConfigListEntry(_("Distanța umbrei"), s.hds_distanta_umbra))
			lista.append(getConfigListEntry(_("Marginea umbrei"), s.hds_umbra_moale))
		lista.append(titlu(_("FUNDALUL")))
		lista.append(getConfigListEntry(_("Fundal în spatele rândurilor"), s.hds_fundal))
		if s.hds_fundal.value != "niciunul":
			lista.append(getConfigListEntry(_("Culoarea fundalului"), s.hds_culoare_fundal))
			lista.append(getConfigListEntry(_("Opacitatea fundalului"), s.hds_opacitate_fundal))
		lista.append(titlu(_("AȘEZAREA")))
		lista.append(getConfigListEntry(_("Înălțimea față de marginea de jos"), s.hds_jos))
		lista.append(getConfigListEntry(_("Distanța dintre rânduri"), s.hds_spatiere))
		lista.append(getConfigListEntry(_("Subtitle text for browser translation"), s.hds_web_text))
		# only when it has something to choose: without OCR service only "clear" remains (Components/HdsSubtitrariAspect.seAlegeMarireaDvb)
		if sa.seAlegeMarireaDvb(s):
			lista.append(titlu(_("SUBTITRĂRILE DVB")))
			lista.append(getConfigListEntry(_("Mărirea subtitrărilor DVB"), s.hds_marire_dvb))
			lista.append(getConfigListEntry(_("Download the subtitle language model automatically"), s.hds_modele_auto))
			# counter and languages: also when OCR is requested only by subtitle translation (enlargement = clear)
			ocr = _ocr()
			if ocr is not None and _ocrLucreaza(ocr, s):
				lista.append(getConfigListEntry(_("Recunoașterea textului"), self.contorOcr))
				if _modeleOcr() is not None:
					lista.append(getConfigListEntry(_("Limbile recunoașterii"), self.limbiOcr))
		self._actualizeazaVedere()
		if not self._toateReglaje:
			vizibile = sa.elemente(s, sa.CHEI_SCURTE)
			lista = [rand for rand in lista if rand[1] is self.stil or rand[1] in vizibile]
		comutator = getConfigListEntry(_("Vedere scurtă") if self._toateReglaje else _("More settings (OK)"), self.vedere)
		lista.insert(1 if self._toateReglaje else len(lista), comutator)
		return lista

	def _actualizeazaVedere(self):
		n = sa.numarReglajeAscunse(self.setari)
		text = "" if self._toateReglaje or not n else _("Changed: %d") % n
		self._puneValoare(self.vedere, "vedere", text)

	def schimbaVedere(self):
		self._toateReglaje = not self._toateReglaje
		self._facLista()
		self["ajutor"].setText(self._textAjutor())

	def _facLista(self):
		"""List again, with cursor on the same setting."""
		curent = self["config"].getCurrent()
		lista = self._randuri()
		self["config"].list = lista
		self["config"].l.setList(lista)
		if curent is not None and len(curent) > 1:
			for i, rand in enumerate(lista):
				if rand[1] is curent[1]:
					self["config"].setCurrentIndex(i)
					self._ultimul = i
					break

	@staticmethod
	def _esteTitlu(rand):
		return rand is not None and len(rand) > 1 and isinstance(rand[1], ConfigNothing)

	def _sariPesteTitlu(self):
		"""Up/down does not stop on group titles: it goes further in the same direction."""
		lista = self["config"]
		i = lista.getCurrentIndex()
		if self._esteTitlu(lista.getCurrent()):
			pas = 1 if i >= self._ultimul else -1
			j = i + pas
			if 0 <= j < len(lista.list):
				self._ultimul = i
				lista.setCurrentIndex(j)
				return
		self._ultimul = i
		self["ajutor"].setText(self._textAjutor())

	def _textAjutor(self):
		"""Below list: on DVB enlargement row, what it does now; on OCR counter, its details; otherwise standard help."""
		rand = self["config"].getCurrent() if "config" in self else None
		if rand is not None and len(rand) > 1 and rand[1] is getattr(self, "vedere", None):
			text = _("Schimbarea vederii păstrează toate valorile.")
			return text if self._toateReglaje else sa.textReglajeAscunse(self.setari) + " " + text
		if rand is not None and len(rand) > 1 and rand[1] is self.setari.hds_marire_dvb:
			text = sa.textNotaMarireDvb()
			ocr = _ocr()
			if self.setari.hds_marire_dvb.value != "ocr" and ocr is not None and _ocrLucreaza(ocr, self.setari):
				text += u" " + _("Recunoașterea textului lucrează și acum: o cere traducerea subtitrărilor.")
			return text
		if rand is not None and len(rand) > 1 and rand[1] is getattr(self, "contorOcr", None):
			ocr = _ocr()
			return ocr.textContorDetalii() if ocr is not None else u""
		if rand is not None and len(rand) > 1 and rand[1] is getattr(self, "limbiOcr", None):
			return _("OK deschide lista limbilor: cele din imagine, cele descărcate și cele care se pot descărca, cu "
				"mărimea fiecăreia.")
		return _("Stânga și dreapta schimbă valoarea, OK deschide lista. Fraza de jos arată "
			"subtitrările text așa cum vor fi.")

	# ------------------------------------------------------------------ OCR counter
	@staticmethod
	def _textContor():
		ocr = _ocr()
		return ocr.textContorScurt() if ocr is not None else u""

	@staticmethod
	def _textLimbi():
		om = _modeleOcr()
		if om is None:
			return u""
		try:
			return om.textScurt()
		except Exception:
			return u""

	def _puneValoare(self, element, cheie, text):
		"""value of a read-only row (a single choice), changed only when it differs"""
		if element.getText() != text:
			# setChoices keeps old description when value remains the same; value= reads it again
			element.setChoices([(cheie, text)], default=cheie)
			element.value = cheie
			for rand in self["config"].list:
				if rand[1] is element:
					self["config"].invalidate(rand)

	def _improspateazaContor(self):
		"""OCR row text and, when cursor is on one, help, after current counter (only what differs changes).
		Number of languages is read only when its row is visible."""
		self._puneValoare(self.contorOcr, "contor", self._textContor())
		if any(rand[1] is self.limbiOcr for rand in self["config"].list):
			self._puneValoare(self.limbiOcr, "limbi", self._textLimbi())
		ajutor = self._textAjutor()
		if self["ajutor"].getText() != ajutor:
			self["ajutor"].setText(ajutor)

	def _contorLaZero(self):
		ocr = _ocr()
		if ocr is not None:
			ocr.puneContorulLaZero()
		self._improspateazaContor()

	def _randuriSchimbate(self, element):
		self._facLista()

	# ------------------------------------------------------------------ ready-made style
	def _stilAles(self, element):
		if self._inStil or element.value == sa.PERSONALIZAT:
			return
		self._inStil = True
		try:
			sa.aplicaStil(element.value)
		finally:
			self._inStil = False
		self._facLista()

	def _setareSchimbata(self, element):
		"""After a setting changed by hand, "Ready-made style" row shows the style that fits (or Custom)."""
		if self._inStil:
			return
		self._actualizeazaVedere()
		stil = sa.stilCurent()
		if stil != self.stil.value:
			self._inStil = True
			try:
				self.stil.value = stil
			finally:
				self._inStil = False
			for rand in self["config"].list:
				if rand[1] is self.stil:
					self["config"].invalidate(rand)

	def _inchis(self):
		self._ceasContor.stop()
		for cheie in ("umbra", "fundal", "contur", "marire_dvb"):
			e = sa.element(cheie, self.setari)
			if self._randuriSchimbate in e.notifiers:
				e.notifiers.remove(self._randuriSchimbate)
		for e in self._toate:
			if self._setareSchimbata in e.notifiers:
				e.notifiers.remove(self._setareSchimbata)

	def _pornit(self):
		sa.aplica()
		self._arataFundalProba()
		self["proba"].arata(sa.textProba())
		self._ceasContor.start(CONTOR_MS, False)

	# ------------------------------------------------------------------ keys
	def keyLeft(self):
		if self["config"].getCurrent() is not None and self["config"].getCurrent()[1] is self.vedere:
			self.schimbaVedere()
			return
		if not self._esteTitlu(self["config"].getCurrent()):
			ConfigListScreen.keyLeft(self)

	def keyRight(self):
		if self["config"].getCurrent() is not None and self["config"].getCurrent()[1] is self.vedere:
			self.schimbaVedere()
			return
		if not self._esteTitlu(self["config"].getCurrent()):
			ConfigListScreen.keyRight(self)

	# ------------------------------------------------------------------ test background
	def _arataFundalProba(self):
		for nume in ("fundal_deschis", "fundal_mediu"):
			if self._fundalProba:
				self[nume].show()
			else:
				self[nume].hide()
		self["key_yellow"].setText(_("Fără fundal de probă") if self._fundalProba else _("Fundal de probă"))

	def schimbaFundalProba(self):
		self._fundalProba = not self._fundalProba
		self._arataFundalProba()

	# ------------------------------------------------------------------ list
	def lista(self):
		"""OK: at Yes/No changes value; at others opens list of all values."""
		rand = self["config"].getCurrent()
		if rand is None or len(rand) < 2 or self._esteTitlu(rand):
			return
		element = rand[1]
		if element is self.vedere:
			self.schimbaVedere()
			return
		if element is self.contorOcr:
			self._contorLaZero()
			return
		if element is self.limbiOcr:
			from Screens.HdsOcrLimbi import HdsOcrLimbi
			self.session.openWithCallback(lambda *a: self._improspateazaContor(), HdsOcrLimbi)
			return
		if isinstance(element, ConfigBoolean):
			element.value = not element.value
			self["config"].invalidateCurrent()
			return
		alegeri = [(descriere, valoare) for valoare, descriere in element.choices.choices]
		valori = [valoare for descriere, valoare in alegeri]
		curenta = valori.index(element.value) if element.value in valori else 0
		from Screens.ChoiceBox import ChoiceBox
		self._inLista = element
		self.session.openWithCallback(self._alesDinLista, ChoiceBox, title=rand[0], list=alegeri, selection=curenta)

	def _alesDinLista(self, ales):
		element = getattr(self, "_inLista", None)
		self._inLista = None
		if ales is None or element is None:
			return
		element.value = ales[1]
		self["config"].invalidateCurrent()

	def valoriImplicite(self):
		"""Blue: all values from the beginning (visible on the spot; kept only with Save)."""
		sa.implicite()
		self._facLista()
		for rand in self["config"].list:
			self["config"].invalidate(rand)

	# ------------------------------------------------------------------ save / cancel
	def salveaza(self):
		for element in self._toate:
			element.save()
		configfile.save()
		sa.aplica()
		# without True: menu (Screens/Menu.py, menuClosed) would then close all menus, not just the screen
		self.close()

	def anuleaza(self):
		with sa.oSinguraAplicare():
			for element in self._toate:
				element.cancel()
		self.close(False)
