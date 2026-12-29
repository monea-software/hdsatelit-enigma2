# Modified by moneasoftware.com and hdsatelit.com, 2026
import re

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Pixmap import Pixmap
from Components.Sources.StaticText import StaticText
from Components.MenuList import MenuList
from enigma import eTimer

# the list parameter of the constructor hides the name
type_list = list

# without answers, a long text makes the window taller (centered), up to so many rows, as much as fits on the screen
RANDURI_MAXIME_FARA_RASPUNS = 9
# with answers (YES / NO), the same: the text grows up to so many rows, and the list goes down under it (for example
# the question after installation, 3 rows in a skin box of 2 and a half rows, it was cut)
RANDURI_MAXIME_CU_RASPUNS = 9
# a text that does not fit even in the grown window is shown on pages (CH+ and CH-,
# and without answers and the arrows); the end of the pages that continues
URMARE_PAGINA = u" \u2026"

# Window from theme HDSatelit (design-web-stitch/skin-pro/messages, Pro and Classic; Eduard, 04.11.2026): bar and sign colored by
# type, title, remaining seconds, text, rows with sign in front (dots), answers and the bottom row with keys. The skin asks for
# it having the widget felBara; another skin remains at the old layout (_fitHeight), with the dots written in the text.
FEL_INFORMARE = "informare"
FEL_SUCCES = "succes"
FEL_AVERTISMENT = "avertisment"
FEL_EROARE = "eroare"
FEL_INTREBARE = "intrebare"
# only for a row of dots: note under the list, with a line above, with lighter text
FEL_NOTA = "nota"
# the roles from the skin's <colors>, so the chosen palette follows
CULORI_FEL = {FEL_INFORMARE: "hdsBrand", FEL_SUCCES: "hdsGood", FEL_AVERTISMENT: "hdsWarn", FEL_EROARE: "hdsBad",
	FEL_INTREBARE: "hdsBrandLight", FEL_NOTA: "hdsBrand"}
PUNCTE_MAXIME = 8
# window distances from the theme, in px at 1080 of rows
SPATIU = 16
SPATIU_NOTE = 14
PADDING_RAND = 5
MARGINE_ECRAN = 20


def titluFel(fel):
	"""Window title when whoever opens it does not give another"""
	return {FEL_SUCCES: _("Gata"), FEL_AVERTISMENT: _("Atenție"), FEL_EROARE: _("Error"),
		FEL_INTREBARE: _("Întrebare")}.get(fel) or _("Message")


def puncteCurate(puncte, fel):
	"""Rows with sign: [(type, text)]; a row given only as text takes the window type. Empty rows are skipped."""
	rez = []
	for p in puncte or []:
		f, t = p if isinstance(p, (tuple, list)) else (fel, p)
		if t:
			rez.append((f or fel, t))
	return rez


def textCuPuncte(text, puncte):
	"""All the text, with the rows after it, with sign in front: for a skin without their place, a summary or a web page."""
	return "\n".join(([text] if text else []) + ["\u2022 " + t for _f, t in puncte])


_DREAPTA = re.compile("[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufefc]")
_LATINE = re.compile("[A-Za-z\u00c0-\u024f]")


class TextMesaj(Label):
	"""TCB2312A (24.12.2026, a window in Arabic on a Novaler 4K PRO): the drawing (font.cpp, renderString) takes the direction of the whole text from
	its first letter, so an Arabic sentence that begins with "HbbTV" came out with its rows upside down. With a mark in front, only on the
	screen, it is drawn as one that begins with an Arabic letter; getText gives the text as it was set."""
	@staticmethod
	def cuDirectia(text):
		return "\u200f" + text if len(_DREAPTA.findall(text)) > len(_LATINE.findall(text)) else text

	def _directia(self):
		text = self.message
		if self.instance and isinstance(text, str) and self.cuDirectia(text) != text:
			self.instance.setText(self.cuDirectia(text))

	def setText(self, text):
		Label.setText(self, text)
		self._directia()

	def postWidgetCreate(self, instance):
		Label.postWidgetCreate(self, instance)
		self._directia()


def _eroareListaIptv(text):
	"""Summarize the extension's failed list request, before any stream exists."""
	if not isinstance(text, str) or not text.startswith("Unable to load the selected free source:"):
		return ""
	incercari = text.partition(" is unreachable. Tried ")[2].partition(". Check the internet connection")[0]
	if not incercari:
		return ""
	# Count attempts, not nested exception names. Never forward a URL or the raw exception to the panel.
	refuz = dns = altele = 0
	for incercare in incercari.split("; "):
		motiv = incercare.partition(": ")[2].strip().rstrip(".")
		if motiv == "Cloudflare blocked":
			refuz += 1
		elif motiv.startswith(("NameResolutionError(", "Failed to resolve ")) or "(Caused by NameResolutionError(" in motiv:
			dns += 1
		else:
			altele += 1
	if not (refuz or dns):
		return ""
	randuri = ["IPTV · " + _("Lista nu a fost descărcată")]
	if refuz:
		randuri.append(_("Serverul a refuzat cererea (%s).") % "Cloudflare" + " × %d" % refuz)
	if dns:
		randuri.append("%s %s (DNS) × %d" % (_("Server"), _("negăsit"), dns))
	if altele:
		randuri.append(_("Altele") + " × %d" % altele)
	randuri.append(_("Redarea nu a pornit. Încearcă din nou."))
	return "\n".join(randuri)


class _HartaPagini(ActionMap):
	"""CH+ and CH- (and |<< >>|, channel list context) for text pages. Keys from the context that it does not
	use (red, green, yellow, blue) go further, to the window map, without "unknown action" in the log."""

	def action(self, context, action):
		fn = self.actions.get(action)
		if fn is None:
			return 0
		fn()
		return 1


def raspunsDinRand(valoare, dinApel=False):
	"""What OK returns on a row from the answers. Our rows have codes 0 (Yes) and 1 (No); a subclass can put True and False, and a
	list given at call (list parameter) returns its values, whatever they are."""
	if dinApel or isinstance(valoare, bool):
		return valoare
	if valoare == 0:
		return True
	if valoare == 1:
		return False
	return valoare


def secundeAsteptare(timeout):
	"""Timeout given by the caller -> seconds (int). What is not a number (None, a text without digits, a function) = no counter (-1): in
	OE-Alliance the screen would crash at `timeout > 0` (support 743109, 12.11.2026)."""
	try:
		return int(timeout)
	except (TypeError, ValueError, OverflowError):
		return -1


def inaltimeText(continut, rand, inaltimeSkin, inaltimeMaxima):
	"""Height of the text box of a message window, for `continut` px of text in rows of `rand` px. Text
	that fits in the skin box receives only its rows. A longer one receives at most `inaltimeMaxima`
	(without answers: up to the bottom edge of the window), only whole rows, so it is not cut after the
	rows from the skin; with answers `inaltimeMaxima` = skin box, so it remains as in the skin. Without
	row height: text + 8 px, at most skin box."""
	if rand <= 0:
		return min(inaltimeSkin, continut + 8)
	# calculateSize gives the drawing edge, without the tail of the letters on the last row: the number of rows is taken
	nevoie = max(1, -(-(continut - 2) // rand)) * rand
	if nevoie <= inaltimeSkin:
		return nevoie
	if inaltimeMaxima <= inaltimeSkin:
		return inaltimeSkin
	return max(inaltimeSkin, min(nevoie, (inaltimeMaxima // rand) * rand))


class _PiesaTema(Label):
	"""The decoration exists on the screen only if the theme declares its geometry."""

	def GUIcreate(self, parent):
		if self.skinAttributes is not None:
			Label.GUIcreate(self, parent)

	def applySkin(self, desktop, screen):
		if self.skinAttributes is None:
			return True
		return Label.applySkin(self, desktop, screen)


class MessageBox(Screen):
	TYPE_YESNO = 0
	TYPE_INFO = 1
	TYPE_WARNING = 2
	TYPE_ERROR = 3
	# types without sign of other images: shown as an information
	TYPE_MESSAGE = 4
	TYPE_NOICON = 5
	secundeInText = False

	# Parameters up to title have the order from other images (their plugins give them positionally too); ours and their other names
	# are given only by name, so a foreign positional value does not reach
	# them. title: window title (otherwise the type's). type: FEL_SUCCES for a success message (otherwise the type comes
	# from type). dots: rows with sign in front, one thing per row, texts or (type, text); text remains
	# above them. picon, typeIcon: sign shown by skins that have signs (False: none). simple, wizard, skin_name, skinName: screen name
	# from skin. list: answer rows [(text, value)], and OK returns the value. timeout_default: answer when time ends.
	# showYESNO: Yes and No answers and for other types than TYPE_YESNO.
	def __init__(self, session, text, type = TYPE_YESNO, timeout = -1, close_on_any_key = False, default = True, enable_input = True, msgBoxID = None,
			picon = None, simple = False, list = None, timeout_default = None, title = None, *, randuri = None, titlu = None, fel = None, puncte = None,
			wizard = False, skin_name = None, windowTitle = None, showYESNO = False, typeIcon = None, timeoutDefault = None, skinName = None,
			closeOnAnyKey = None, enableInput = None, hdsMeniu = False, actiuneGalbena = None, textGalben = None):
		# order of other images: list in the fifth place
		if isinstance(close_on_any_key, (type_list, tuple)):
			list, close_on_any_key = close_on_any_key, False
		if closeOnAnyKey is not None:
			close_on_any_key = closeOnAnyKey
		if enableInput is not None:
			enable_input = enableInput
		self.type = type
		Screen.__init__(self, session)
		if hdsMeniu and type != self.TYPE_YESNO and not list and not showYESNO:
			from Tools.HdsMeniuMesaj import leaga
			leaga(self)
		# name from skin: the requested one, then our screen, so a foreign subclass without its own screen does not remain empty
		nume = skin_name or skinName
		nume = [nume] if isinstance(nume, str) else type_list(nume or [])
		if wizard:
			nume.append("MessageBoxWizard")
		if simple:
			nume.append("MessageBoxSimple")
		if self.__class__ is not MessageBox:
			nume.append(self.__class__.__name__)
		self.skinName = nume + ["MessageBox"] if nume else "MessageBox"
		self.timeout_default = timeout_default if timeout_default is not None else timeoutDefault
		self.fel = fel or {self.TYPE_YESNO: FEL_INTREBARE, self.TYPE_WARNING: FEL_AVERTISMENT,
			self.TYPE_ERROR: FEL_EROARE}.get(type, FEL_INFORMARE)
		self.puncte = puncteCurate(puncte, self.fel)
		if type == self.TYPE_ERROR and not (list or showYESNO or self.puncte):
			diagnostic = _eroareListaIptv(text)
			if diagnostic:
				self.hdsEroareListaIptv = text = diagnostic
		# textSus: text above the rows; text: all, with the rows in it, as long as it is not known if the skin has room for them
		self.textSus = text
		if self.puncte:
			text = textCuPuncte(text, self.puncte)
		# label text only while rows stay separate (_layoutWithTheme); otherwise it is self.text, which a subclass can also change
		self.textEticheta = None
		self.cuTema = False
		self.cuSecunde = False
		self["secunde"] = StaticText("")
		for nume in ("felBara", "felSemn", "ramaDr", "ramaJos", "linieNote", "linieJos"):
			self[nume] = _PiesaTema("")
		self["tastaOk"] = _PiesaTema("OK")
		self["indiciu"] = _PiesaTema("")
		self.actiuneGalbena = actiuneGalbena if callable(actiuneGalbena) and enable_input else None
		self["tastaGalbena"] = _PiesaTema("")
		self["indiciuGalben"] = _PiesaTema(textGalben or "")
		if self.actiuneGalbena is None:
			self["tastaGalbena"].hide()
			self["indiciuGalben"].hide()
		for i in range(PUNCTE_MAXIME):
			self["semn%d" % i] = _PiesaTema("")
			self["punct%d" % i] = _PiesaTema("")
		self.setTitle(titlu or title or windowTitle or titluFel(self.fel))

		self.msgBoxID = msgBoxID
		# how many rows the text can grow with answers (YES / NO) before it goes to pages; a long message that
		# the user must read entirely before answering requires more than RANDURI_MAXIME_CU_RASPUNS
		self.randuriCuRaspuns = randuri or RANDURI_MAXIME_CU_RASPUNS

		self["text"] = TextMesaj(text)
		self["Text"] = StaticText(text)
		self["selectedChoice"] = StaticText()

		self.text = text
		self.close_on_any_key = close_on_any_key

		self["ErrorPixmap"] = Pixmap()
		self["QuestionPixmap"] = Pixmap()
		self["InfoPixmap"] = Pixmap()
		self["WarningPixmap"] = Pixmap()
		self.timerRunning = False
		# a plugin that wanted openWithCallback puts the answer function in the timeout place (CI+ Helper:
		# open(MessageBox, text, TYPE_YESNO, self.restart_gui)): no counter, and the function receives the answer as at
		# openWithCallback. Session.open puts callback = None after __init__, so the link is made at the first boot.
		if callable(timeout):
			print("[MessageBox] functia raspunsului (%s) data pe locul lui timeout: primeste raspunsul" %
				getattr(timeout, "__qualname__", type(timeout).__name__))
			self.raspunsDinTimeout = timeout
			self.onFirstExecBegin.append(self.__legaRaspunsul)
			timeout = -1
		self.initTimeout(timeout)

		self.list = []
		# sign: window type, another if requested, none at False
		semn = typeIcon if typeIcon is not None else picon
		if semn is None or semn is True:
			semn = type
		self.picon = semn is not False
		if type == self.TYPE_ERROR:
			try:
				from Components import HdsAfisaj
				HdsAfisaj.mesaj("evenimente.eroare", True)
			except Exception:
				pass
		for valoare, poza in ((self.TYPE_ERROR, "ErrorPixmap"), (self.TYPE_YESNO, "QuestionPixmap"), (self.TYPE_INFO, "InfoPixmap"), (self.TYPE_WARNING, "WarningPixmap")):
			if semn is False or semn != valoare:
				self[poza].hide()
		# foreign themes (standard names): a single "icon" picture with the pictures in the order question, information,
		# warning, error, message (pixmaps="..."), chosen by type; only under a theme other than HD Satelit
		from Components.HdsNumeStandard import adauga
		from Components.Pixmap import MultiPixmap
		if adauga(self, "icon", MultiPixmap) is not None:
			# without requested picture (picon/typeIcon False): False == 0 in Python, so first self.picon
			self._semnOea = semn if self.picon and semn in (self.TYPE_YESNO, self.TYPE_INFO, self.TYPE_WARNING, self.TYPE_ERROR, self.TYPE_MESSAGE) else None
			self.onLayoutFinish.append(self._puneSemnOea)

		self.listaDinApel = bool(list)
		self.randInceput = 0
		if list:
			self.list = list
			if default is False:
				self.randInceput = 1
			elif default is not True and isinstance(default, int):
				self.randInceput = default
		elif type == self.TYPE_YESNO or showYESNO:
			# HDSatelit: answers with capital letter ("Yes" / "No"), as in the rest of the windows; small "yes" / "no" remain
			# the setting values (ConfigYesNo)
			if default == True:
				self.list = [ (_("Yes"), 0), (_("No"), 1) ]
			else:
				self.list = [ (_("No"), 1), (_("Yes"), 0) ]

		if self.list:
			self["selectedChoice"].setText(self.list[0][0])
		self["list"] = MenuList(self.list)

		# text pages, when it does not fit (_splitIntoPages, after window layout); their map is started only then
		self.paginiText = []
		self.paginaText = 0
		self.cuTaste = enable_input
		self["paginiText"] = _HartaPagini(["ChannelSelectBaseActions"], {
			"nextBouquet": self.paginaAnterioara,
			"prevBouquet": self.paginaUrmatoare,
			"prevMarker": self.paginaAnterioara,
			"nextMarker": self.paginaUrmatoare,
		}, -1)
		self["paginiText"].setEnabled(False)

		self.onLayoutFinish.append(self._marimeDupaText)

		if enable_input:
			if self.actiuneGalbena is not None:
				self["galbenActions"] = _HartaPagini(["ColorActions"], {"yellow": self.galben}, -2)
			self["actions"] = ActionMap(["MsgBoxActions", "DirectionActions"],
				{
					"cancel": self.cancel,
					"ok": self.ok,
					"alwaysOK": self.alwaysOK,
					"up": self.up,
					"down": self.down,
					"left": self.left,
					"right": self.right,
					"upRepeated": self.up,
					"downRepeated": self.down,
					"leftRepeated": self.left,
					"rightRepeated": self.right,
					# arrow lift: nothing to do, but linked, so the log does not write "unknown action"
					"upUp": self._nimic,
					"downUp": self._nimic,
					"leftUp": self._nimic,
					"rightUp": self._nimic,
				}, -1)

	def _nimic(self):
		pass

	def galben(self):
		"""Only the caller that requests a yellow action can use it."""
		if self.actiuneGalbena is not None:
			self._logAnswer("yellow", True)
			self.actiuneGalbena()
			self.close(True)

	def _puneSemnOea(self):
		"""foreign themes "icon" picture: index = window type (0 question ... 4 message); without type, hidden"""
		if self._semnOea is None:
			self["icon"].hide()
		else:
			self["icon"].setPixmapNum(self._semnOea)

	def _marimeDupaText(self):
		if self.randInceput:
			self["list"].moveToIndex(self.randInceput)
			if self["list"].getCurrent():
				self["selectedChoice"].setText(self["list"].getCurrent()[0])
		try:
			# every component has an instance; only those in the skin have attributes
			if self["felBara"].skinAttributes is not None:
				self.cuTema = True
				self.cuSecunde = any(getattr(r, "source", None) is self["secunde"] for r in self.renderer)
				self._aseazaCuTema()
			else:
				self._potrivesteInaltimea()
		except Exception as eroare:
			print("[MessageBox] marimea dupa text: %s" % eroare)
		try:
			self._imparteInPagini()
		except Exception as eroare:
			print("[MessageBox] paginile textului: %s" % eroare)

	def _imparteInPagini(self):
		"""A text that does not fit in its box (as much as it reached after _fitHeight: up to 9 rows, as the screen) is
		split into pages measured with the label itself (Screens/Setup.imparteAjutorul: at spaces, as many words
		as possible per page, with "..." at the end of those that continue). The last row of each page says the
		page and the keys (_pageSign; its place is measured with the largest page numbers). Only whole rows, as at
		ScrollLabel. A text that fits remains exactly as before."""
		from enigma import fontRenderClass
		eticheta = self["text"].instance
		text = getattr(self, "textEticheta", None)
		if text is None:
			text = self.text
		# without keys (enable_input=False) nothing could change the page: it remains as before
		if eticheta is None or not text or not isinstance(text, str) or not self.cuTaste:
			return
		caseta = eticheta.size().height()
		rand = int(fontRenderClass.getInstance().getLineHeight(eticheta.getFont()) or 0)
		if rand <= 0:
			return
		caseta = (caseta // rand) * rand

		def inaltimea(t):
			eticheta.setText(TextMesaj.cuDirectia(t))
			return eticheta.calculateSize().height()

		# calculateSize gives the letter box: 2 px of tolerance, as in inaltimeText
		if inaltimea(text) - 2 <= caseta:
			eticheta.setText(TextMesaj.cuDirectia(text))
			return
		semn = max(1, -(-(inaltimea(self._semnPagina(88, 88)) - 2) // rand)) * rand
		loc = caseta - semn
		pagini = []
		if loc >= rand:
			from Screens.Setup import imparteAjutorul
			pagini = imparteAjutorul(text, lambda t: inaltimea(t) - 2 <= loc, URMARE_PAGINA)
		if len(pagini) < 2:
			eticheta.setText(TextMesaj.cuDirectia(text))
			return
		self.paginiText = pagini
		self.paginaText = 0
		self._arataPagina()
		self["paginiText"].setEnabled(True)

	def _semnPagina(self, pagina, pagini):
		p = _("page %d of %d") % (pagina, pagini)
		if self.list:
			return _("CH+ și CH-: altă pagină (%s)") % p
		return _("Sus, Jos, CH+ și CH-: altă pagină (%s)") % p

	def _arataPagina(self):
		n = len(self.paginiText)
		self["text"].setText(self.paginiText[self.paginaText] + "\n" + self._semnPagina(self.paginaText + 1, n))

	def _schimbaPagina(self, pas):
		if len(self.paginiText) < 2:
			return
		# the user is reading: the window no longer closes by itself
		self.stopTimer()
		p = max(0, min(len(self.paginiText) - 1, self.paginaText + pas))
		if p != self.paginaText:
			self.paginaText = p
			self._arataPagina()

	def paginaUrmatoare(self):
		self._schimbaPagina(1)

	def paginaAnterioara(self):
		self._schimbaPagina(-1)

	def _sageataPeText(self, pas):
		"""Without answers, the arrows give the page of the split text; with answers they remain the list's."""
		if len(self.paginiText) > 1 and not self.list:
			self._schimbaPagina(pas)
			return True
		return False

	def _aseazaCuTema(self):
		"""Window from theme, from top to bottom: title and its line, text as much as it needs, rows with sign (each with its rows,
		under the first letter, not under the sign), answers, bottom row with keys; type bar and margins hold the whole
		height, and the window remains on the same center. Labels on a row stay up in their box, and the box is put after the
		font row height: that is how letters align, regardless of the signs in the text (centering from skin is taken after
		letters in text). What does not fit on screen goes to pages (_splitIntoPages); too many rows go into text."""
		from enigma import eSize, ePoint, fontRenderClass, getDesktop
		from skin import parseColor
		ecran = getDesktop(0).size().height()

		def px(v):
			return int(round(v * ecran / 1080.0))
		randare = fontRenderClass.getInstance()

		def randDe(w):
			return int(randare.getLineHeight(w.getFont()) or 0) or px(40)

		def laMijloc(w, centru):
			r = randDe(w)
			w.move(ePoint(w.position().x(), centru - r // 2))
			w.resize(eSize(w.size().width(), r))

		culoare = parseColor(CULORI_FEL.get(self.fel, CULORI_FEL[FEL_INFORMARE]))
		for nume in ("felBara", "felSemn"):
			if self[nume].instance is not None:
				self[nume].instance.setBackgroundColor(culoare)
		# title and seconds: in the middle of the sign
		semnFel = self["felSemn"].instance
		if semnFel is not None:
			centru = semnFel.position().y() + semnFel.size().height() // 2
			for r in self.renderer:
				if getattr(r, "source", None) in (self["Title"], self["secunde"]) and getattr(r, "instance", None) is not None:
					laMijloc(r.instance, centru)
		eticheta = self["text"].instance
		pt, mt = eticheta.position(), eticheta.size()
		fereastra = self.instance.size()
		rand = randDe(eticheta)
		spatiu = px(SPATIU)
		y = pt.y()

		lista = self["list"].instance
		cuLista = lista is not None and len(self.list) > 0
		# THM0112B: with space between answers (itemSpacing of Simple theme, card-rows) the list needs it between rows,
		# otherwise the last answer went to the next page: and Yes/No (list from skin) grows with it. Without space,
		# as until now (only the list given by the caller fits to its rows).
		spatiuRaspunsuri = self._spatiuRaspunsuri() if cuLista else 0
		if cuLista and (self.listaDinApel or spatiuRaspunsuri):
			n = min(len(self.list), 8)
			lista.resize(eSize(lista.size().width(), n * int(lista.getItemHeight() or 56) + (n - 1) * spatiuRaspunsuri))
		tasta, indiciu, linieJos = self["tastaOk"].instance, self["indiciu"].instance, self["linieJos"].instance
		cuBanda = bool(self.cuTaste and all(self[n].skinAttributes is not None for n in ("tastaOk", "indiciu", "linieJos")))
		inaltimeTasta = tasta.size().height() if tasta is not None else 0
		sub = spatiu + lista.size().height() if cuLista else 0
		sub += (spatiu + 1 + px(12) + inaltimeTasta + px(14)) if cuBanda else px(16)
		locEcran = ecran - 2 * px(MARGINE_ECRAN) - y - sub

		# rows with sign: measured with each one's label; too many or too high remain in text, on pages
		randuri, inaltimi = [], []
		if self["punct0"].skinAttributes is not None and len(self.puncte) <= PUNCTE_MAXIME:
			for i, (fel, text) in enumerate(self.puncte):
				w = self["punct%d" % i]
				if fel == FEL_NOTA:
					if indiciu is not None:
						w.instance.setFont(indiciu.getFont())
					w.instance.setForegroundColor(parseColor("hdsText2"))
				w.setText(text)
				r = randDe(w.instance)
				inaltimi.append(max(1, -(-(w.instance.calculateSize().height() - 2) // r)) * r + px(PADDING_RAND) * 2)
			cuNote = any(f == FEL_NOTA for f, _t in self.puncte)
			total = spatiu + sum(inaltimi) + (px(SPATIU_NOTE) if cuNote else 0)
			if self.puncte and total + (rand if self.textSus else 0) <= locEcran:
				randuri = self.puncte
				sub += total
				locEcran -= total
		if randuri:
			self.textEticheta = self.textSus
			self["text"].setText(self.textSus)
		for i in range(len(randuri), PUNCTE_MAXIME):
			self["semn%d" % i].hide()
			self["punct%d" % i].hide()
		if not any(f == FEL_NOTA for f, _t in randuri):
			self["linieNote"].hide()

		# text: whole rows, as much as it needs and as much as fits on screen
		if self.textEticheta if self.textEticheta is not None else self.text:
			randuriMaxime = (getattr(self, "randuriCuRaspuns", None) or RANDURI_MAXIME_CU_RASPUNS) if cuLista else RANDURI_MAXIME_FARA_RASPUNS
			maxima = max(rand, min(randuriMaxime * rand, locEcran))
			nevoie = max(1, -(-(eticheta.calculateSize().height() - 2) // rand)) * rand
			inaltime = min(nevoie, (maxima // rand) * rand)
			eticheta.resize(eSize(mt.width(), inaltime))
			y += inaltime
		else:
			eticheta.hide()
			y -= spatiu

		if randuri:
			y += spatiu
			nota = False
			for i, (fel, _text) in enumerate(randuri):
				if fel == FEL_NOTA and not nota:
					nota = True
					self["linieNote"].instance.move(ePoint(pt.x(), y + px(SPATIU_NOTE) // 2 - 1))
					y += px(SPATIU_NOTE)
				semn, w = self["semn%d" % i].instance, self["punct%d" % i].instance
				r = randDe(w)
				semn.move(ePoint(semn.position().x(), y + px(PADDING_RAND) + (r - semn.size().height()) // 2))
				semn.setBackgroundColor(parseColor(CULORI_FEL.get(fel, CULORI_FEL[FEL_INFORMARE])))
				w.move(ePoint(w.position().x(), y + px(PADDING_RAND)))
				w.resize(eSize(w.size().width(), inaltimi[i] - 2 * px(PADDING_RAND)))
				y += inaltimi[i]
		if cuLista:
			y += spatiu
			lista.move(ePoint(lista.position().x(), y))
			y += lista.size().height()
		elif lista is not None:
			lista.hide()

		if cuBanda:
			y += spatiu
			linieJos.move(ePoint(linieJos.position().x(), y))
			y += 1 + px(12)
			if cuLista:
				# at a question, keys are said in a sentence, on the whole row
				self["tastaOk"].hide()
				indiciu.move(ePoint(pt.x(), y))
				indiciu.resize(eSize(mt.width(), indiciu.size().height()))
				self["indiciu"].setText(_("Alege cu săgețile și apasă OK.") if self.listaDinApel else _("Săgețile sus și jos aleg, OK confirmă, EXIT înseamnă „Nu”."))
			else:
				tasta.move(ePoint(tasta.position().x(), y))
				self["indiciu"].setText(_("Închide"))
				galben, textGalben = self["tastaGalbena"].instance, self["indiciuGalben"].instance
				if self.actiuneGalbena is not None and galben is not None and textGalben is not None:
					indiciu.resize(eSize(max(1, galben.position().x() - px(16) - indiciu.position().x()), indiciu.size().height()))
					galben.move(ePoint(galben.position().x(), y + (inaltimeTasta - galben.size().height()) // 2))
					laMijloc(textGalben, y + inaltimeTasta // 2)
			laMijloc(indiciu, y + inaltimeTasta // 2)
			y += inaltimeTasta + px(14)
		else:
			for nume in ("tastaOk", "indiciu", "linieJos"):
				self[nume].hide()
			y += px(16)
		if not cuBanda or cuLista:
			self["tastaGalbena"].hide()
			self["indiciuGalben"].hide()

		if self["felBara"].instance is not None:
			self["felBara"].instance.resize(eSize(self["felBara"].instance.size().width(), y))
		if self["ramaDr"].instance is not None:
			self["ramaDr"].instance.resize(eSize(self["ramaDr"].instance.size().width(), y))
		if self["ramaJos"].instance is not None:
			self["ramaJos"].instance.move(ePoint(0, y - 1))
		pozitie = self.instance.position()
		sus = max(0, min(pozitie.y() + (fereastra.height() - y) // 2, ecran - y))
		self.instance.resize(eSize(fereastra.width(), y))
		self.instance.move(ePoint(pozitie.x(), sus))

	def _spatiuRaspunsuri(self):
		"""Space between answers on screen: itemSpacing="x,y" of the list from skin, with screen scale, as in skin.py (at 720p
		the skin comes already rewritten at screen resolution, and scale is 1); 0 without it."""
		try:
			v = dict(self["list"].skinAttributes or ()).get("itemSpacing")
			if not v:
				return 0
			parti = [int(p) for p in str(v).split(",")]
			y = max(0, parti[1] if len(parti) > 1 else parti[0])
		except (ValueError, TypeError, KeyError, AttributeError):
			return 0
		try:
			scara = self.scale[1]
			return y * int(scara[0]) // int(scara[1])
		except (AttributeError, TypeError, IndexError, ValueError, ZeroDivisionError):
			return y

	def _potrivesteInaltimea(self):
		"""Text window: a fixed-size skin (space for a few lines and two answers) leaves a large gap under a short
		message. Only when the skin requests it, with the MessageBoxDupaText parameter (bottom margin, in px, from
		<hdsparameters>). The text shrinks to its height (at least one line), the list moves up under it and remains
		as in the skin, and without answers it disappears; the window shrinks and stays centered. Without answers,
		text longer than the skin box moves down into the list area (inaltimeText) and, when it still does not fit,
		the window grows up and down, centered, up to RANDURI_MAXIME_FARA_RASPUNS lines (at most the screen height),
		instead of the text being truncated. With answers, text longer than the skin box makes it taller (up to RANDURI_MAXIME_CU_RASPUNS
		lines or as requested by the `randuri` parameter, as much as fits on screen with the list below), the list moves down by the same difference,
		and the window grows centered. When shrinking, nothing changes if another window element would remain
		outside it."""
		from skin import getParameterFromSkin
		from enigma import eSize, ePoint, fontRenderClass, getDesktop
		marja, dinSkin = getParameterFromSkin("MessageBoxDupaText", 0)
		text = self["text"].instance
		if not dinSkin or self.instance is None or text is None:
			return
		pt, mt = text.position(), text.size()
		rand = int(fontRenderClass.getInstance().getLineHeight(text.getFont()) or 0)
		continut = text.calculateSize().height()
		lista = self["list"].instance
		cuLista = lista is not None and len(self.list) > 0
		fereastra = self.instance.size()
		maxima = mt.height() if cuLista else fereastra.height() - max(0, marja) - pt.y()
		ecran = 0
		if rand > 0:
			ecran = getDesktop(0).size().height()
			margini = 2 * pt.y() + 2 * max(0, marja)
			if not cuLista:
				maxima = max(maxima, min(RANDURI_MAXIME_FARA_RASPUNS * rand, ecran - margini))
			else:
				# below the text remain the space up to the list and the list, as they are in the skin
				pl, ml = lista.position(), lista.size()
				sub = max(0, pl.y() - pt.y() - mt.height()) + ml.height()
				randuri = getattr(self, "randuriCuRaspuns", None) or RANDURI_MAXIME_CU_RASPUNS
				maxima = max(maxima, min(randuri * rand, ecran - margini - sub))
		inaltime = inaltimeText(continut, rand, mt.height(), maxima)
		scade = mt.height() - inaltime
		if cuLista:
			pl, ml = lista.position(), lista.size()
			if pl.y() < pt.y() + mt.height():
				return
			jos = pl.y() - scade + ml.height()
		else:
			jos = pt.y() + inaltime
		inaltimeNoua = jos + max(0, marja)
		if inaltimeNoua > fereastra.height() and (not ecran or inaltimeNoua > ecran):
			return
		pastrate = (self["text"], self["list"])
		widgeturi = [x for x in list(self.values()) + list(self.renderer) if x not in pastrate]
		for x in widgeturi + list(self.additionalWidgets):
			w = getattr(x, "instance", None)
			if w is None:
				continue
			p, m = w.position(), w.size()
			if m.width() > 2 and m.height() > 2 and p.y() + m.height() > inaltimeNoua:
				return
		text.resize(eSize(mt.width(), inaltime))
		if cuLista:
			lista.move(ePoint(pl.x(), pl.y() - scade))
		elif lista is not None:
			lista.hide()
		pozitie = self.instance.position()
		y = pozitie.y() + (fereastra.height() - inaltimeNoua) // 2
		if ecran:
			y = max(0, min(y, ecran - inaltimeNoua))
		self.instance.resize(eSize(fereastra.width(), inaltimeNoua))
		self.instance.move(ePoint(pozitie.x(), y))

	def __legaRaspunsul(self):
		# openWithCallback (after open) places its own function over this; otherwise the answer goes to the one given as timeout
		if getattr(self, "callback", None) is None:
			self.callback = self.raspunsDinTimeout

	def initTimeout(self, timeout):
		timeout = secundeAsteptare(timeout)
		self.timeout = timeout
		if timeout > 0:
			self.timer = eTimer()
			self.timer.callback.append(self.timerTick)
			self.onExecBegin.append(self.startTimer)
			self.origTitle = None
			if self.execing:
				self.timerTick()
			else:
				self.onShown.append(self.__onShown)
			self.timerRunning = True
		else:
			self.timerRunning = False

	def __onShown(self):
		self.onShown.remove(self.__onShown)
		self.timerTick()

	def startTimer(self):
		self.timer.start(1000)

	def stopTimer(self):
		if self.timerRunning:
			del self.timer
			self.onExecBegin.remove(self.startTimer)
			if self.cuTema and self.cuSecunde:
				self["secunde"].setText("")
			else:
				self.setTitle(self.origTitle)
			self.timerRunning = False

	def timerTick(self):
		if self.execing:
			self.timeout -= 1
			if self.cuTema and self.cuSecunde:
				# the seconds have their place, to the right of the title; ModeQuestion writes them in the text, as before
				if not self.secundeInText:
					self["secunde"].setText(_("Se închide în %d s") % self.timeout)
			else:
				if self.origTitle is None:
					self.origTitle = self.instance.getTitle()
				self.setTitle(self.origTitle + " (" + str(self.timeout) + ")")
			if self.timeout == 0:
				self.timer.stop()
				self.timerRunning = False
				self.timeoutCallback()

	def _logAnswer(self, action, value, label=None):
		try:
			if not self.list:
				return
			from Tools.HdsJurnalInterfata import logDialog
			if action == "yellow":
				label = self["indiciuGalben"].getText() or "yellow"
			if label is None:
				# A timeout can return a different value from the highlighted row.
				# Do not compare arbitrary callback objects or confuse False with 0.
				scalar = type(value) in (str, bytes, int, float)
				for row in self.list:
					result = raspunsDinRand(row[1], self.listaDinApel)
					if result is value or (scalar and type(result) is type(value) and result == value):
						label = row[0]
						break
				else:
					label = str(value) if isinstance(value, bool) else "default"
			logDialog("MessageBox", action, self.text, label)
		except Exception:
			# Diagnostics must not change the result of the dialog.
			pass

	def timeoutCallback(self):
		print("Timeout!")
		if self.timeout_default is not None:
			self._logAnswer("timeout", self.timeout_default)
			self.close(self.timeout_default)
		else:
			self._answerTimedOut = True
			try:
				self.ok()
			finally:
				self._answerTimedOut = False

	def cancel(self):
		self._logAnswer("exit", False, "cancel")
		self.close(False)

	def ok(self):
		if self.list:
			row = self["list"].getCurrent()
			result = raspunsDinRand(row[1], self.listaDinApel)
			self._logAnswer("timeout" if getattr(self, "_answerTimedOut", False) else "select", result, row[0])
			self.close(result)
		else:
			self.close(True)

	def yes(self):
		self._logAnswer("yes", True)
		self.close(True)

	def no(self):
		self._logAnswer("no", False)
		self.close(False)

	def autoResize(self):
		"""For skins calling it from an applet: the window fits itself, after positioning (_sizeByText)."""
		pass

	def alwaysOK(self):
		self._logAnswer("alwaysOK", True)
		self.close(True)

	def up(self):
		if self._sageataPeText(-1):
			return
		self.move(self["list"].instance.moveUp)

	def down(self):
		if self._sageataPeText(1):
			return
		self.move(self["list"].instance.moveDown)

	def left(self):
		if self._sageataPeText(-1):
			return
		self.move(self["list"].instance.pageUp)

	def right(self):
		if self._sageataPeText(1):
			return
		self.move(self["list"].instance.pageDown)

	def move(self, direction):
		if self.close_on_any_key:
			self._logAnswer("anyKey", True)
			self.close(True)
		self["list"].instance.moveSelection(direction)
		if self.list:
			self["selectedChoice"].setText(self["list"].getCurrent()[0])
		self.stopTimer()

	def __repr__(self):
		return str(type(self)) + "(" + self.text + ")"
