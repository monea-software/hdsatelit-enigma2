# Modificat de moneasoftware.com si hdsatelit.com, 2026
import skin
from .HTMLComponent import HTMLComponent
from .GUIComponent import GUIComponent
from Components.Element import notifyChanged
from enigma import eLabel, eWidget, eSlider, fontRenderClass, ePoint, eSize

# RCZ1412A: de la atatea caractere, textul care numai creste (consola) se reaseaza cel mult o data la 150 ms
PRAG_AMANARE = 4096

class ScrollLabel(HTMLComponent, GUIComponent):
	def __init__(self, text="", showscrollbar=True):
		# showscrollbar=False (pluginurile straine, AutoBackup): fara bara de derulare, ca scrollbarMode="showNever"
		GUIComponent.__init__(self)
		self.message = text
		self.instance = None
		self.long_text = None
		self.scrollbar = None
		self.pages = None
		self.total = None
		self.onChanged = []
		# showOnDemand (bara numai cand textul are mai multe pagini), showAlways, showNever; din skin
		self.scrollbarMode = "showOnDemand" if showscrollbar else "showNever"

	def applySkin(self, desktop, parent):
		ret = False
		if self.skinAttributes is not None:
			# scrollbarMode e al barei de derulare, nu al etichetei: eLabel nu il are („attribute not applied” in jurnal)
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
			# borderColor/borderWidth sunt ale barei de derulare (mai jos); pe eticheta ar fi conturul textului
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
		# pasul pentru goLineUp/goLineDown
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
		# showBottom (numele din alte imagini, WarderPiconHub): textul asezat ramane derulat la capat, pe ultima pagina, ca un
		# jurnal care creste; fara el, de la inceput, ca pana acum
		if text is None:
			text = ""
		elif isinstance(text, str):
			# Filtram caracterele surogate (U+D800 pana la U+DFFF) pentru compatibilitate garantata cu SWIG std::string
			# OPT1 (0.8.0): fara bucla Python pe fiecare caracter (jurnalele receptoarelor: firul interfetei tinut pana la 45 s
			# la consolele care rescriu tot textul la fiecare bucata, 19 receptoare). encode() in C spune daca sunt surogate;
			# numai atunci o expresie le scoate. Acelasi text la iesire.
			try:
				text.encode("utf-8")
			except UnicodeEncodeError:
				text = __import__("re").sub("[\ud800-\udfff]", "", text)
		elif isinstance(text, bytes):
			text = text.decode("utf-8", "replace")
		else:
			text = str(text)

		import time
		# RCZ1412A (14.12.2026, rapoartele receptoarelor 0.8.0: firul interfetei ocupat 7-14 s in ScrollLabel.setText <-
		# consola pluginului ElieSatPanel PanelConsole.dataAvail, 14 receptoare): consolele care pun la fiecare bucata TOT
		# textul (setText(getText() + bucata)) reasezau tot jurnalul de fiecare data. Ca la appendText: cand textul doar
		# creste si s-a asezat acum mai putin de 150 ms, textul e pastrat pe loc (getText il da), iar asezarea se face o
		# data, la capatul celor 150 ms. Pozitia ramane cea pe care o dadea setText (sus, sau jos cu showBottom/lastPage).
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
		# HDSatelit (blocaj real gasit si reprodus in emulator, "main thread is non-idle! display
		# spinner!", la LogManagerViewLog): daca applySkin() nu a asezat inca widget-ul (skinAttributes
		# None, de exemplu la primul apel al lui setText() dintr-un ecran nou, inainte ca skin-ul sa fi fost
		# rezolvat), pageHeight poate iesi 0 SAU NEGATIV. Codul vechi verifica doar "if self.pageHeight"
		# (adevarat pentru orice valoare nenula, inclusiv negativa) si intra in bucla de paginare de mai jos
		# -- cu pageHeight negativ, "total" SCADE la fiecare pas in loc sa creasca, deci "while total <
		# text_height" nu se opreste niciodata cand text_height e pozitiv: bucla infinita, thread-ul
		# principal ramane blocat la nesfarsit. Garda de mai jos cere explicit pageHeight POZITIV inainte de
		# a intra in bucla; textul tot s-a asezat mai sus, doar paginarea/scrollbar-ul raman nedisponibile
		# pana la un applySkin ulterior cu geometrie valida.
		if not (self.pageHeight and self.pageHeight > 0):
			if self.scrollbar is not None:
				self.scrollbar.hide()
			self.total = None
			self.pages = None
			notifyChanged(self)
			return
		text_height=self.long_text.calculateSize().height()
		# HDSatelit: eticheta lunga are cel putin max(pageHeight*64, 32768) puncte
		# (applySkin); un text mai inalt (un jurnal de mii de randuri) se numara pe pagini dupa toata inaltimea lui, dar se
		# desena numai pana la capatul etichetei, deci ultimele pagini ieseau goale. Eticheta creste cat textul; asezarea
		# textului (lib/gdi/font.cpp) nu se opreste oricum la inaltimea etichetei, iar desenul ramane taiat la ce se vede.
		marime = self.long_text.size()
		if text_height + self.pageHeight > marime.height():
			self.long_text.resize(eSize(marime.width(), text_height + self.pageHeight))
		pages = max(1, (text_height + self.pageHeight - 1) // self.pageHeight)
		total = pages * self.pageHeight
		if pages > 1:
			self.total = total
			self.pages = pages
			# getattr: o extensie care mosteneste ScrollLabel fara ScrollLabel.__init__ nu are atributul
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
		# showBottom ca in alte imagini: textul adaugat (un jurnal care creste) se vede, deci implicit derulat la capat.
		# setText primeste numai textul: un ScrollLabel mostenit cu setText(self, text) merge la fel.
		old_text = self.getText() or ""
		if isinstance(text, bytes):
			text = text.decode("utf-8", "replace")
		elif not isinstance(text, str):
			text = "" if text is None else str(text)
		if isinstance(old_text, bytes):
			old_text = old_text.decode("utf-8", "replace")
		import time
		# Consolele adauga multe bucati intr-o singura trezire. Textul ramane complet in memorie;
		# numai geometria se reface o data la 150 ms. setText explicit ramane imediat.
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
		# RCZ1412A: cat textul asteapta asezarea (consola care tot adauga), sfarsitul se tine minte, ca la goBottom, fara a
		# reaseza tot textul la fiecare bucata; asezarea de la capatul celor 150 ms il duce jos.
		if getattr(self, "_textAmanat", False):
			self._textJos = True
			return
		self.goBottom()

	# numele din pluginurile scrise pentru alte imagini (managerul de fisiere FileCommander le leaga de sageti): un rand, o
	# pagina, inceputul, sfarsitul; isNavigationNeeded = textul are mai mult de o pagina (inainte de asezare: nu)
	def _mutaLa(self, y):
		"""textul derulat cu y puncte, intre inceput si ultima pagina"""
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
