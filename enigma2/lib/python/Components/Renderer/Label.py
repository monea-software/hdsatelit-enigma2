# Modificat de moneasoftware.com si hdsatelit.com, 2026
from Components.VariableText import VariableText
from .Renderer import Renderer

from enigma import eLabel

class Label(VariableText, Renderer):
	def __init__(self):
		Renderer.__init__(self)
		VariableText.__init__(self)

	GUI_WIDGET = eLabel

	# HDSatelit 0.7.6 (TSR, raportul 2152): Renderer.connect (Element.connectUpstream) cheama deja changed, iar aici urma inca
	# unul, deci fiecare eticheta cerea textul convertorului de doua ori cand se construieste ecranul (readSkin). Un convertor de
	# tema care citeste din retea in getText (NOVTemp: 10,4 s la pornire) tinea firul interfetei de doua ori mai mult. Legatura
	# se face ca in Element.connect, fara cererea din mijloc; textul se cere o singura data, dupa ce legatura e completa (ca a
	# doua cerere de pana acum, a carei valoare ramanea).
	# CBS1 (0.7.8): when that request raises, the link is undone (Renderer.connectSingleRequest); otherwise the label
	# stayed in the converter's downstream list although readSkin skipped the widget, and the converter's Poll timer
	# raised the same error from C++ every few seconds (CobaltFHD second infobar 10 and 13, FhromaExtra.py:72).
	def connect(self, source):
		self.connectSingleRequest(source)

	def changed(self, what):
		if what[0] == self.CHANGED_CLEAR:
			self.text = ""
		else:
			self.text = self.source.text
		self.potrivesteMarit()

	def applySkin(self, desktop, parent):
		# Reapplying attributes without a font must start from the chosen font,
		# not from the smaller font left by the preceding AM/PM fit.
		self._restaureazaFontOra()
		ret = Renderer.applySkin(self, desktop, parent)
		font = getattr(self.instance, "getFont", lambda: None)() if self.instance is not None else None
		self._hdsClockFont = None
		if font is not None:
			from enigma import gFont
			self._hdsClockFont = gFont(font.family, font.pointSize)
		self._hdsClockFit = None
		self.potrivesteMarit()
		return ret

	def _restaureazaFontOra(self):
		fit = getattr(self, "_hdsClockFit", None)
		self._hdsClockFit = None
		if fit is not None and fit[0] is self.instance:
			font = self.instance.getFont()
			# An external font change belongs to the caller, even during a fit.
			if font is not None and (font.family, font.pointSize) == fit[-2:]:
				self.instance.setFont(self._hdsClockFont)

	# HDSatelit: with a larger text size (config.osd.fontscale over 100, Screens/FontSetup.py) the font of a one-line
	# text stays at the size the viewer chose; a text wider than its box scrolls (lib/gui/elabel.h, eDerulare) instead of
	# getting a smaller font. Only the optional AM/PM clock fits its expanded text in the clock box.
	def potrivesteMarit(self):
		inst = self.instance
		font = getattr(self, "_hdsClockFont", None)
		if inst is None or font is None:
			return
		from Tools.HdsFormatOra import ora12, potrivesteEticheta, eOraAmPm
		text = self.text
		if not (ora12() and eOraAmPm(text)):
			# Ordinary labels do not use geometry, at either clock setting.
			# Only leaving an actual fit needs to restore the chosen font.
			self._restaureazaFontOra()
			return
		fit = getattr(self, "_hdsClockFit", None)
		current = inst.getFont()
		if current is None:
			self._hdsClockFit = None
			return
		if fit is None or fit[0] is not inst or (current.family, current.pointSize) != fit[-2:]:
			from enigma import gFont
			font = self._hdsClockFont = gFont(current.family, current.pointSize)
		size = inst.size()
		semn = (inst, text, size.width(), size.height(), font.family, font.pointSize)
		if fit is not None and fit[:6] == semn:
			return
		result = potrivesteEticheta(inst, text, font, True)
		self._hdsClockFit = semn + (result.family, result.pointSize)

