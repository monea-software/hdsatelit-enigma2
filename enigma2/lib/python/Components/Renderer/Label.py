# Modified by moneasoftware.com and hdsatelit.com, 2026
from Components.VariableText import VariableText
from .Renderer import Renderer

from enigma import eLabel

class Label(VariableText, Renderer):
	def __init__(self):
		Renderer.__init__(self)
		VariableText.__init__(self)

	GUI_WIDGET = eLabel
	_hdsClockFit = None

	# HDSatelit 0.7.6 (TSR, report 2152): Renderer.connect (Element.connectUpstream) already calls changed, and another one
	# followed here, so each label requested converter text twice when building the screen (readSkin). A theme converter reading
	# from the network in getText (NOVTemp: 10.4 s at boot) held the UI thread twice as long. The link is made as in
	# Element.connect, without the middle request; text is requested once, after the link is complete (like the second request
	# until now, whose value remained). CBS1 (0.7.8):
	# when that request raises, the link is undone (Renderer.connectSingleRequest); otherwise the label stayed in
	# the converter's downstream list although readSkin skipped the widget, and the converter's Poll timer raised
	# the same error from C++ every few seconds (CobaltFHD second infobar 10 and 13, FhromaExtra.py:72).
	def connect(self, source):
		self.connectSingleRequest(source)

	def changed(self, what):
		if what[0] == self.CHANGED_CLEAR:
			text = ""
		else:
			text = self.source.text
		self.text = text
		# VIT2212A: only a text with AM/PM, or one that had it, has something to fit; no call for the other ~120 texts of one channel change
		if self._hdsClockFit is not None or (text and (text.__class__ is not str or text[-1] == "M")):
			self.potrivesteMarit()

	def applySkin(self, desktop, parent):
		# Reapplying attributes without a font must start from the chosen font,
		# not from the smaller font left by the preceding AM/PM fit.
		self._restaureazaFontOra()
		ret = Renderer.applySkin(self, desktop, parent)
		# Save the native font only when an AM/PM fit actually needs it.
		self._hdsClockFont = None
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
		if inst is None:
			return
		# VIT2112A: runs at every text of every label; the common case (no AM/PM) makes no calls
		try:
			self._hdsClockFont
		except AttributeError:
			return
		text = self.text
		try:
			fit = self._hdsClockFit
		except AttributeError:
			fit = None
		clock = False
		if text and (text.__class__ is not str or text[-1] == "M") and isinstance(text, str) and text.endswith((" AM", " PM")):
			from Tools.HdsFormatOra import ora12, potrivesteEticheta, eOraAmPm
			clock = eOraAmPm(text) and ora12()
		if not clock:
			if fit is not None:
				self._restaureazaFontOra()
			return
		font = self._hdsClockFont
		current = inst.getFont() if hasattr(inst, "getFont") else None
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

