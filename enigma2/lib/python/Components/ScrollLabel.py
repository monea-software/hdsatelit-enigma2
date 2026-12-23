# Modified by moneasoftware.com and hdsatelit.com, 2026
import skin
from .HTMLComponent import HTMLComponent
from .GUIComponent import GUIComponent
from Components.Element import notifyChanged
from enigma import eLabel, eWidget, eSlider, fontRenderClass, ePoint, eSize

# RCZ1412A: due to so many characters, text that only grows (console) is re-laid out at most once every 150 ms.
PRAG_AMANARE = 4096

class ScrollLabel(HTMLComponent, GUIComponent):
	def __init__(self, text="", showscrollbar=True):
		# showscrollbar=False (foreign plugins, AutoBackup): without scrollbar, like scrollbarMode="showNever".
		GUIComponent.__init__(self)
		self.message = text
		self.instance = None
		self.long_text = None
		self.scrollbar = None
		self.pages = None
		self.total = None
		self.onChanged = []
		# showOnDemand (bar only when text has multiple pages), showAlways, showNever; from skin.
		self.scrollbarMode = "showOnDemand" if showscrollbar else "showNever"

	def applySkin(self, desktop, parent):
		ret = False
		if self.skinAttributes is not None:
			# scrollbarMode belongs to the scrollbar, not the label: eLabel does not have it ("attribute not applied" in log).
			atribute = []
			for (attrib, value) in self.skinAttributes:
				if attrib == "scrollbarMode":
					if value in ("showOnDemand", "showAlways", "showNever"):
						self.scrollbarMode = value
					else:
						skin.skinWarning("ScrollLabel: scrollbarMode=\"%s\" not applied" % value)
				else:
					atribute.append((attrib, value))
			self.skinAttributes = atribute
			# borderColor/borderWidth belong to the scrollbar (below); on the label it would be the text outline.
			skin.applyAllAttributes(self.long_text, desktop, [a for a in self.skinAttributes if a[0] not in ("borderColor", "borderWidth")], parent.scale)
			widget_attribs = [ ]
			scrollbar_attribs = [ ]
			for (attrib, value) in self.skinAttributes:
				if attrib.find("borderColor") != -1 or attrib.find("borderWidth") != -1:
					scrollbar_attribs.append((attrib,value))
				if attrib.find("transparent") != -1 or attrib.find("backgroundColor") != -1 or attrib == "zPosition":
					widget_attribs.append((attrib,value))
			skin.applyAllAttributes(self.instance, desktop, widget_attribs, parent.scale)
			skin.applyAllAttributes(self.scrollbar, desktop, scrollbar_attribs+widget_attribs, parent.scale)
			ret = True
		s = self.long_text.size()
		self.instance.move(self.long_text.position())
		lineheight=fontRenderClass.getInstance().getLineHeight( self.long_text.getFont() )
		if not lineheight:
			lineheight = 30 # assume a random lineheight if nothing is visible
		# step for goLineUp/goLineDown.
		self.lineHeight = lineheight
		lines = (int)(s.height() // lineheight)
		self.pageHeight = (int)(lines * lineheight)
		self.instance.resize(eSize(s.width(), self.pageHeight+(int)(lineheight//6)))
		self.scrollbar.move(ePoint(s.width()-20,0))
		self.scrollbar.resize(eSize(20,self.pageHeight+(int)(lineheight//6)))
		self.scrollbar.setOrientation(eSlider.orVertical);
		self.scrollbar.setRange(0,100)
		self.scrollbar.setBorderWidth(1)
		self.long_text.move(ePoint(0,0))
		self.long_text.resize(eSize(s.width()-30, max(self.pageHeight*64, 32768)))
		self.setText(self.message)
		return ret

	def setText(self, text, showBottom=False):
		# showBottom (name from other images, WarderPiconHub): laid-out text remains scrolled at the end, on the last page, like
		# a growing log; without it, from the beginning, as before.
		if text is None:
			text = ""
		elif isinstance(text, str):
			# Filter surrogate characters (U+D800 to U+DFFF) for guaranteed compatibility with SWIG std::string
			# OPT1 (0.8.0): without Python loop on each character (receiver logs: UI thread held up to 45 s on consoles
			# that rewrite all text at each chunk, 19 receivers). encode() in C says if there are surrogates; only
			# then an expression removes them. Same text at output.
			try:
				text.encode("utf-8")
			except UnicodeEncodeError:
				text = __import__("re").sub("[\ud800-\udfff]", "", text)
		elif isinstance(text, bytes):
			text = text.decode("utf-8", "replace")
		else:
			text = str(text)

		import time
		# RCZ1412A (14.12.2026, receiver reports 0.8.0: UI thread occupied 7-14 s in ScrollLabel.setText <- ElieSatPanel
		# PanelConsole.dataAvail plugin console, 14 receivers): consoles that put ALL text at each chunk (setText(getText()
		# + chunk)) re-laid out the entire log every time. Like appendText: when text only grows and was laid
		# out less than 150 ms ago, text is kept in place (getText gives it), and layout is done once, at the
		# end of the 150 ms. Position remains the one given by setText (top, or bottom with showBottom/lastPage).
		vechi = getattr(self, "message", None)
		if (self.long_text is not None and isinstance(vechi, str) and len(vechi) >= PRAG_AMANARE
				and not getattr(self, "_asezareFortata", False) and len(text) > len(vechi) and text.startswith(vechi)
				and (getattr(self, "_textAmanat", False) or time.monotonic() - getattr(self, "_ultimTextLa", -1.0) < 0.15)):
			self.message = text
			if self._amanaText(showBottom):
				return

		self.message = text
		if self.long_text is None:
			notifyChanged(self)
			return
		self._ultimTextLa = time.monotonic()
		self._textAmanat = False
		self.long_text.move(ePoint(0,0))
		try:
			self.long_text.setText(self.message)
		except Exception as e:
			print("[ScrollLabel setText error]", type(self.message), e)
			try:
				self.long_text.setText(self.message.encode("utf-8", "replace").decode("latin1"))
			except Exception:
				pass
		# HDSatelit (real deadlock found and reproduced in emulator, "main thread is non-idle!
		# display spinner!", at LogManagerViewLog): if applySkin() has not yet positioned the widget
		# (skinAttributes None, e.g., at the first call of setText() from a new screen, before the skin has
		# been resolved), pageHeight can result in 0 OR NEGATIVE. The old code only checked "if self.pageHeight"
		# (true for any non-zero value, including negative) and entered the pagination loop below -- with a
		# negative pageHeight, "total" DECREASES at each step instead of increasing, so "while total
		# < text_height" never stops when text_height is positive: infinite loop, main thread remains
		# blocked indefinitely. The guard below explicitly requires a POSITIVE pageHeight before entering
		# the loop; the text is still laid out above, only pagination/scrollbar remain unavailable
		# until a subsequent applySkin with valid geometry.
		if not (self.pageHeight and self.pageHeight > 0):
			if self.scrollbar is not None:
				self.scrollbar.hide()
			self.total = None
			self.pages = None
			notifyChanged(self)
			return
		text_height=self.long_text.calculateSize().height()
		# HDSatelit: long label has at least max(pageHeight*64, 32768) points
		# (applySkin); taller text (a log of thousands of lines) is counted in pages based on its full height, but was only
		# drawn up to the end of the label, so the last pages appeared empty. The label grows with the text; text layout
		# (lib/gdi/font.cpp) does not stop at the label height anyway, and the drawing remains clipped to what is visible.
		marime = self.long_text.size()
		if text_height + self.pageHeight > marime.height():
			self.long_text.resize(eSize(marime.width(), text_height + self.pageHeight))
		pages = max(1, (text_height + self.pageHeight - 1) // self.pageHeight)
		total = pages * self.pageHeight
		if pages > 1:
			self.total = total
			self.pages = pages
			# getattr: an extension inheriting ScrollLabel without ScrollLabel.__init__ lacks the attribute
			if getattr(self, "scrollbarMode", "showOnDemand") == "showNever":
				self.scrollbar.hide()
			else:
				self.scrollbar.show()
				self.updateScrollbar()
			if showBottom:
				self.goBottom()
		else:
			self.total = None
			self.pages = None
			if getattr(self, "scrollbarMode", "showOnDemand") == "showAlways":
				self.scrollbar.setStartEnd(0, 100)
				self.scrollbar.show()
			else:
				self.scrollbar.hide()

		notifyChanged(self)

	def appendText(self, text, showBottom=True):
		# showBottom as in other images: added text (a growing log) is visible, so implicitly scrolled to the end. setText
		# receives only the text: an inherited ScrollLabel with setText(self, text) works the same.
		old_text = self.getText() or ""
		if isinstance(text, bytes):
			text = text.decode("utf-8", "replace")
		elif not isinstance(text, str):
			text = "" if text is None else str(text)
		if isinstance(old_text, bytes):
			old_text = old_text.decode("utf-8", "replace")
		import time
		# Consoles add many chunks in a single wake-up. Text remains fully in memory; only geometry
		# is recalculated once every 150 ms. Explicit setText remains immediate.
		if self.long_text is not None and time.monotonic() - getattr(self, "_ultimTextLa", -1.0) < 0.15:
			self.message = old_text + text
			if self._amanaText(showBottom):
				return
		if len(old_text) > 0:
			self.setText(old_text + text)
		else:
			self.setText(text)
		if showBottom and getattr(self, "_textAmanat", False):
			self._textJos = True
		elif showBottom:
			self.goBottom()

	def _amanaText(self, jos):
		try:
			ceas = getattr(self, "_textCeas", None)
			if ceas is None:
				from enigma import eTimer
				ceas = self._textCeas = eTimer()
				ceas.callback.append(self._golesteText)
			self._textAmanat = True
			self._textJos = jos
			if not ceas.isActive():
				ceas.start(150, True)
			return True
		except Exception:
			self._textAmanat = False
			return False

	def _golesteText(self):
		if not getattr(self, "_textAmanat", False):
			return
		jos = getattr(self, "_textJos", False)
		self._textAmanat = False
		self._asezareFortata = True
		try:
			self.setText(self.message)
		finally:
			self._asezareFortata = False
		if jos:
			self.goBottom()

	def updateScrollbar(self):
		start = -self.long_text.position().y() * 100 // self.total
		vis = self.pageHeight * 100 // self.total;
		self.scrollbar.setStartEnd(start, start+vis)
		notifyChanged(self)

	def getText(self):
		return self.message

	def GUIcreate(self, parent):
		self.instance = eWidget(parent)
		self.scrollbar = eSlider(self.instance)
		self.long_text = eLabel(self.instance)

	def GUIdelete(self):
		ceas = getattr(self, "_textCeas", None)
		if ceas is not None:
			ceas.stop()
			if self._golesteText in ceas.callback:
				ceas.callback.remove(self._golesteText)
		self._textCeas = None
		self._textAmanat = False
		self.long_text = None
		self.scrollbar = None
		self.instance = None

	def pageUp(self):
		self._golesteText()
		if self.total is not None:
			curPos = self.long_text.position()
			if curPos.y() < 0:
				self.long_text.move( ePoint( curPos.x(), curPos.y() + self.pageHeight ) )
				self.updateScrollbar()

	def pageDown(self):
		self._golesteText()
		if self.total is not None:
			curPos = self.long_text.position()
			if self.total-self.pageHeight >= abs( curPos.y() - self.pageHeight ):
				self.long_text.move( ePoint( curPos.x(), curPos.y() - self.pageHeight ) )
				self.updateScrollbar()

	def isAtLastPage(self):
		if self.total is None or self.long_text is None:
			return True
		return self.total - self.pageHeight <= abs(self.long_text.position().y())

	def getPos(self):
		return abs(self.long_text.position().y()) if self.long_text is not None else 0

	def setPos(self, pos):
		self._golesteText()
		if self.total is not None and self.long_text is not None:
			self.long_text.move(ePoint(self.long_text.position().x(), -max(0, pos)))
			self.updateScrollbar()

	def firstPage(self):
		self._golesteText()
		if self.total is not None and self.long_text is not None:
			curPos = self.long_text.position()
			self.long_text.move(ePoint(curPos.x(), 0))
			self.updateScrollbar()

	def lastPage(self):
		# HDSatelit: pages is None when the text fits on one page. Python 2 took 1 < None as false;
		# Python 3 raises TypeError, and in Screens.Console (runFinished, called from C++) that ended in bsodFatal.
		# RCZ1412A: as long as text awaits layout (console keeps adding), the end is remembered, like in goBottom, without
		# re-laying out all text for every chunk; layout at the end of the 150 ms brings it down.
		if getattr(self, "_textAmanat", False):
			self._textJos = True
			return
		self.goBottom()

	# names from plugins written for other images (FileCommander links them to arrows): one row, one
	# page, start, end; isNavigationNeeded = text has more than one page (before layout: no)
	def _mutaLa(self, y):
		"""text scrolled by y points, between start and last page"""
		if self.total is None or self.long_text is None:
			return
		y = max(0, min(y, self.total - self.pageHeight))
		self.long_text.move(ePoint(self.long_text.position().x(), -y))
		self.updateScrollbar()

	def goLineUp(self):
		self._mutaLa(self.getPos() - (getattr(self, "lineHeight", 0) or 30))

	def goLineDown(self):
		self._mutaLa(self.getPos() + (getattr(self, "lineHeight", 0) or 30))

	def goPageUp(self):
		self.pageUp()

	def goPageDown(self):
		self.pageDown()

	def goTop(self):
		self.firstPage()

	def goBottom(self):
		if getattr(self, "_textAmanat", False):
			self._textJos = True
			return
		if self.total is not None:
			self._mutaLa(self.total - self.pageHeight)

	def isNavigationNeeded(self):
		return self.total is not None

	def produceHTML(self):
		return self.getText()
