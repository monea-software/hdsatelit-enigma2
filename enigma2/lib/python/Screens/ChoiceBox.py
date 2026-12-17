# Modificat de moneasoftware.com si hdsatelit.com, 2026
from Screens.Screen import Screen
from Components.ActionMap import NumberActionMap
from Components.Label import Label
from Components.ChoiceList import ChoiceEntryComponent, ChoiceList
from Components.Sources.StaticText import StaticText

DIGIT_KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"]

# Pluginurile scrise pentru alte imagini tin ordinea unor liste in config.misc.pluginlist.<nume> (textul unei liste Python cu
# textele randurilor): ChoiceBox(..., reorderConfig="fcBookmarksOrder") la semnele de carte ale managerului de fisiere
# FileCommander, care si scrie singur valoarea (si o citeste cu eval). Setarile se fac aici, la incarcarea modulului, ca
# in acele imagini; valoarea implicita e lista goala.
ORDINI_LISTE = ("eventinfoOrder", "extensionOrder", "fcBookmarksOrder")

def _setariOrdine():
	try:
		from Components.config import config, ConfigSubsection, ConfigText
		# ConfigSubsection da KeyError (nu AttributeError) pentru un nume lipsa, deci se intreaba direct continutul
		if "pluginlist" not in config.misc.content.items:
			config.misc.pluginlist = ConfigSubsection()
		for nume in ORDINI_LISTE:
			if nume not in config.misc.pluginlist.content.items:
				setattr(config.misc.pluginlist, nume, ConfigText(default = "[]"))
	except Exception as e:
		print("[ChoiceBox] ordinea listelor: %r" % (e,))

_setariOrdine()

def ordoneazaDupaSetare(lista, nume):
	"""randurile (text, ...) in ordinea din config.misc.pluginlist.<nume>; cele care nu sunt acolo raman dupa ele, in
	ordinea lor. Cu o setare lipsa sau stricata lista ramane cum e."""
	try:
		from ast import literal_eval
		from Components.config import config
		ordine = literal_eval(getattr(config.misc.pluginlist, nume).value)
		if not isinstance(ordine, (list, tuple)):
			return lista
	except Exception:
		return lista
	loc = {}
	for i, text in enumerate(ordine):
		if isinstance(text, str):
			loc.setdefault(text, i)
	return sorted(lista, key = lambda x: loc.get(x[0] if isinstance(x, (list, tuple)) and x else x, len(loc)))

class ChoiceBox(Screen):
	def __init__(self, session, title = "", list = [], keys = None, selection = 0, skin_name = [], reorderConfig = "",
			text = None, choiceList = None, buttonList = None, skinName = None, windowTitle = None, titlebartext = None,
			allowCancel = None, allow_cancel = None, enableWrapAround = False, **altele):
		# HDSatelit: numele din alte imagini ale acelorasi argumente (pluginurile scrise pentru ele): text = textul de sus,
		# choiceList = list, buttonList = keys, skinName = skin_name, windowTitle/titlebartext = titlul ferestrei,
		# allowCancel/allow_cancel=False = IESIRE nu inchide. Ordinea pozitionala ramane a noastra (title, list, keys...),
		# aceeasi cu a clasei ChoiceBox de acolo.
		if altele:
			print("[ChoiceBox] argumente necunoscute, ignorate: %s" % ", ".join(sorted(altele)))
		if choiceList is not None and not list:
			list = choiceList
		if buttonList is not None and keys is None:
			keys = buttonList
		if skinName and not skin_name:
			skin_name = skinName
		windowTitle = windowTitle or titlebartext
		if text is not None:
			if title and not windowTitle:
				windowTitle = title
			title = text
		if skin_name is None:
			skin_name = []
		self.hdsTitluFereastra = windowTitle
		self.hdsPoateIesi = not (allowCancel is False or allow_cancel is False)
		if list is None:
			list = []
		if keys is not None and not isinstance(keys, type([])):
			keys = [k for k in keys]
		Screen.__init__(self, session)
		if reorderConfig:
			list = ordoneazaDupaSetare(list, reorderConfig)

		if isinstance(skin_name, str):
			skin_name = [skin_name]
		self.skinName = skin_name + ["ChoiceBox"] 

		self["text"] = Label(title)
		# titlul ferestrei: cel pus de apelant cu setTitle dupa deschidere, altfel unul general (bara de sus nu ramane goala)
		self.setTitle(_("Alege"))
		if self.hdsTitluFereastra:
			self.setTitle(self.hdsTitluFereastra)
		# temele din alte imagini cer „windowtitle” (titlul, cand nu folosesc Title) si „description”; numai sub o tema straina
		try:
			from Components.HdsNumeStandard import adauga
			from Components.Sources.StaticText import StaticText as _St
			adauga(self, "windowtitle", lambda: _St(self.hdsTitluFereastra or ""))
			adauga(self, "description", lambda: Label(""))
		except Exception as e:
			print("[ChoiceBox] nume standard: %r" % (e,))
		self.list = []
		self.summarylist = []
		# only a list that gets no key at all from ChoiceBox (no keys from the caller, more rows than digits) lets
		# green pick the highlighted row; see keyGreen
		self.__greenPicksHighlighted = keys is None and len(list) > len(DIGIT_KEYS)
		if keys is None:
			# Without keys from the caller: the digits 1..9, 0 only when the whole list fits in them, a longer list
			# gets no key at all. A key on only some rows moves their text to another margin (ChoicelistName versus
			# ChoicelistNameSingle), and a color key bound to a fixed row picks that row whatever row is highlighted.
			keys = DIGIT_KEYS[:len(list)] if len(list) <= len(DIGIT_KEYS) else []
		self.__keys = keys + (len(list) - len(keys)) * [""]
			
		self.keymap = {}
		pos = 0
		for x in list:
			strpos = str(self.__keys[pos])
			self.list.append(ChoiceEntryComponent(key = strpos, text = x))
			if self.__keys[pos] != "":
				self.keymap[self.__keys[pos]] = list[pos]
			self.summarylist.append((self.__keys[pos],x[0]))
			pos += 1
		# enableWrapAround: UP on the first row goes to the last one and DOWN on the last row to the first (blue button list);
		# passed only when asked, so a ChoiceList replaced by a plugin with the old signature keeps working
		if enableWrapAround:
			self["list"] = ChoiceList(list = self.list, selection = selection, enableWrapAround = True)
		else:
			self["list"] = ChoiceList(list = self.list, selection = selection)
		self["summary_list"] = StaticText()
		self.updateSummary()
				
		self["actions"] = NumberActionMap(["WizardActions", "InputActions", "ColorActions", "DirectionActions"], 
		{
			"ok": self.go,
			"back": self.cancel,
			"1": self.keyNumberGlobal,
			"2": self.keyNumberGlobal,
			"3": self.keyNumberGlobal,
			"4": self.keyNumberGlobal,
			"5": self.keyNumberGlobal,
			"6": self.keyNumberGlobal,
			"7": self.keyNumberGlobal,
			"8": self.keyNumberGlobal,
			"9": self.keyNumberGlobal,
			"0": self.keyNumberGlobal,
			"red": self.keyRed,
			"green": self.keyGreen,
			"yellow": self.keyYellow,
			"blue": self.keyBlue,
			"up": self.up,
			"down": self.down
		}, -1)
		# cu textul marit randurile cresc (Components/ChoiceList.py) si lista se strange la randuri intregi; fereastra
		# creste ea, ca sa se vada cate randuri se vad la 100 % (hdsRanduriMarite)
		self.onLayoutFinish.append(self.hdsRanduriMarite)
		self.onLayoutFinish.append(self.hdsTextIntreg)

	def hdsTextIntreg(self):
		"""Masoara intrebarea cu fontul aplicat; lista si subsolul coboara impreuna."""
		try:
			from enigma import eSize, ePoint, getDesktop
			text, lista = self["text"].instance, self["list"].instance
			if text is None or lista is None or self.instance is None:
				return
			masura = text.calculateSize().height()
			pt, mt = text.position(), text.size()
			pl, ml = lista.position(), lista.size()
			if masura <= mt.height() and pt.y() >= 0 and pt.y() + mt.height() <= pl.y():
				return
			sus = max(0, pt.y())
			inaltimeText = max(mt.height(), masura + 8 if masura > mt.height() else mt.height())
			fereastra, pozitie = self.instance.size(), self.instance.position()
			client = self.instance.child().size()
			ecran = getDesktop(0).size().height()
			rand = max(1, lista.getItemHeight())
			liber = max(0, ecran - fereastra.height())
			crestere = min(max(0, sus + inaltimeText + 8 - pl.y()), liber + max(0, ml.height() - rand))
			if crestere <= 0:
				return
			strangere = max(0, crestere - liber)
			jos = pl.y() + ml.height()
			for x in list(self.values()) + list(self.renderer) + list(self.additionalWidgets):
				w = getattr(x, "instance", None)
				if w is None or w is text or w is lista:
					continue
				pw = w.position()
				if pw.y() >= pt.y() + mt.height():
					w.move(ePoint(pw.x(), pw.y() + crestere - (strangere if pw.y() >= jos else 0)))
			text.move(ePoint(pt.x(), sus))
			text.resize(eSize(mt.width(), min(inaltimeText, pl.y() + crestere - sus - 8)))
			lista.move(ePoint(pl.x(), pl.y() + crestere))
			lista.resize(eSize(ml.width(), ml.height() - strangere))
			inaltime = fereastra.height() + crestere - strangere
			self.instance.resize(eSize(client.width(), client.height() + crestere - strangere))
			self.instance.move(ePoint(pozitie.x(), max(0, min(pozitie.y() - (crestere - strangere) // 2, ecran - inaltime))))
		except Exception as e:
			print("[ChoiceBox] textul intreg:", e)

	def hdsRanduriMarite(self):
		"""Textul marit (Marimea textului peste 100 %): lista arata cate randuri arata caseta ei din skin (toate, cand la
		100 % incap toate). Lista creste cu diferenta, ce e sub ea coboara, iar fereastra creste pe acelasi centru, cat
		incape pe ecran. La 100 % nimic nu se schimba."""
		try:
			from Components.HdsMarireText import procent
			from enigma import eSize, ePoint, getDesktop
			p = procent()
			lista = self["list"]
			inst = lista.instance
			if p <= 100 or inst is None or self.instance is None:
				return
			a = dict(lista.skinAttributes or ())
			rand_skin = int(a.get("itemHeight", 0))
			inalt_skin = int(str(a.get("size", "0,0")).split(",")[1])
			if rand_skin <= 0 or inalt_skin <= 0:
				return
			rand = rand_skin * p // 100
			randuri = min(len(self.list), inalt_skin // rand_skin)
			pl, ml = inst.position(), inst.size()
			d = randuri * rand - ml.height()
			if d <= 0:
				return
			fereastra, pozitie = self.instance.size(), self.instance.position()
			ecran = getDesktop(0).size().height()
			# cat incape pe ecran: randuri intregi
			loc = ecran - fereastra.height()
			if d > loc:
				d = max(0, (ml.height() + loc) // rand * rand - ml.height())
				if d <= 0:
					return
			jos = pl.y() + ml.height()
			for x in list(self.values()) + list(self.renderer) + list(self.additionalWidgets):
				w = getattr(x, "instance", None)
				if w is None or w is inst:
					continue
				pw = w.position()
				if pw.y() >= jos:
					w.move(ePoint(pw.x(), pw.y() + d))
			inst.resize(eSize(ml.width(), ml.height() + d))
			y = max(0, min(pozitie.y() - d // 2, ecran - fereastra.height() - d))
			self.instance.resize(eSize(fereastra.width(), fereastra.height() + d))
			self.instance.move(ePoint(pozitie.x(), y))
		except Exception as e:
			print("[ChoiceBox] randurile la textul marit:", e)

	def autoResize(self):
		"""HDSatelit 0.8.0 (GLS2): temele facute pentru imaginile OE-Alliance cheama din codul lor de skin (applet
		onLayoutFinish) self.autoResize(), ca fereastra sa se stranga la randurile listei (FullHDGlass: ChoiceBox de
		1200x780 si pentru doua randuri). Fara metoda, codul temei cadea in jurnal si fereastra ramanea mare. Lista se
		strange la randurile ei (itemHeight din skin), ce e sub ea urca, iar fereastra se strange pe acelasi centru. Temele
		noastre nu il cheama; cu textul marit (hdsRanduriMarite) nu se strange nimic. Nu arunca."""
		try:
			from enigma import eSize, ePoint
			try:
				from Components.HdsMarireText import procent
				if procent() > 100:
					return
			except Exception:
				pass
			lista = self["list"]
			inst = lista.instance
			if inst is None or self.instance is None:
				return
			rand = int(dict(lista.skinAttributes or ()).get("itemHeight", 0) or 0)
			if rand <= 0:
				return
			ml, pl = inst.size(), inst.position()
			d = ml.height() - max(1, len(self.list)) * rand
			if d <= 0:
				return
			jos = pl.y() + ml.height()
			for x in list(self.values()) + list(self.renderer) + list(self.additionalWidgets):
				w = getattr(x, "instance", None)
				if w is None or w is inst:
					continue
				pw = w.position()
				if pw.y() >= jos:
					w.move(ePoint(pw.x(), pw.y() - d))
			inst.resize(eSize(ml.width(), ml.height() - d))
			fereastra, pozitie = self.instance.size(), self.instance.position()
			self.instance.resize(eSize(fereastra.width(), fereastra.height() - d))
			self.instance.move(ePoint(pozitie.x(), pozitie.y() + d // 2))
		except Exception as e:
			print("[ChoiceBox] autoResize:", e)

	def keyLeft(self):
		pass
	
	def keyRight(self):
		pass
	
	def up(self):
		if len(self["list"].list) > 0:
			while 1:
				self["list"].instance.moveSelection(self["list"].instance.moveUp)
				self.updateSummary(self["list"].l.getCurrentSelectionIndex())
				if self["list"].l.getCurrentSelection()[0][0] != "--" or self["list"].l.getCurrentSelectionIndex() == 0:
					break

	def down(self):
		if len(self["list"].list) > 0:
			while 1:
				self["list"].instance.moveSelection(self["list"].instance.moveDown)
				self.updateSummary(self["list"].l.getCurrentSelectionIndex())
				if self["list"].l.getCurrentSelection()[0][0] != "--" or self["list"].l.getCurrentSelectionIndex() == len(self["list"].list) - 1:
					break

	# runs a number shortcut
	def keyNumberGlobal(self, number):
		self.goKey(str(number))

	# runs the current selected entry
	def go(self):
		cursel = self["list"].l.getCurrentSelection()
		if cursel:
			self.goEntry(cursel[0])
		else:
			self.cancel()

	# runs a specific entry
	def goEntry(self, entry):
		if len(entry) > 2 and isinstance(entry[1], str) and entry[1] == "CALLFUNC":
			# CALLFUNC wants to have the current selection as argument
			arg = self["list"].l.getCurrentSelection()[0]
			entry[2](arg)
		else:
			self.close(entry)

	# lookups a key in the keymap, then runs it
	def goKey(self, key):
		if key in self.keymap:
			entry = self.keymap[key]
			self.goEntry(entry)

	# runs a color shortcut
	def keyRed(self):
		self.goKey("red")

	def keyGreen(self):
		# A long list without keys (see __init__): green picks the highlighted row, like OK. Everywhere else green does
		# only what the caller bound to it, as before: in a short list with digits, a list opened with keys=[] or a
		# question with "Yes" on the first row, green alone never picks a row.
		if self.__greenPicksHighlighted:
			self.go()
		else:
			self.goKey("green")

	def keyYellow(self):
		self.goKey("yellow")

	def keyBlue(self):
		self.goKey("blue")

	def updateSummary(self, curpos=0):
		def text(valoare):
			return valoare.decode('utf-8', 'replace') if isinstance(valoare, bytes) else valoare
		pos = 0
		summarytext = ""
		for entry in self.summarylist:
			if pos > curpos-2 and pos < curpos+5:
				if pos == curpos:
					summarytext += ">"
				else:
					summarytext += text(entry[0])
				summarytext += ' ' + text(entry[1]) + '\n'
			pos += 1
		self["summary_list"].setText(summarytext)

	def cancel(self):
		if not getattr(self, "hdsPoateIesi", True):
			return
		self.close(None)
