# Modified by moneasoftware.com and hdsatelit.com, 2026
from traceback import print_exc
from .GUIComponent import GUIComponent
from .MenuList import dupaCreareaComponentelor
from skin import applyAllAttributes
from Tools.CList import CList
from .Sources.StaticText import StaticText

def _intregi(fabrica):
	"""ePoint/eSize which also accept floats (rounded); other arguments pass through unchanged."""
	def fa(*argumente):
		return fabrica(*[int(round(a)) if isinstance(a, float) else a for a in argumente])
	return fa


def _execApplet(cod, g, l):
	"""Skin code (applet). Under an external theme written for Python 2 (positions with "/", thus floats, which
	ePoint and eSize do not accept: "argument 1 of type 'int'"), ePoint and eSize round while the code runs.
	On our themes, the code runs exactly as before."""
	if callable(cod):
		cod()
		return
	try:
		from skin import altSkinActiv
		extern = altSkinActiv()
	except Exception:
		extern = False
	if not extern:
		exec((cod), g, l)
		return
	import enigma
	vechi = (enigma.ePoint, enigma.eSize)
	enigma.ePoint, enigma.eSize = _intregi(vechi[0]), _intregi(vechi[1])
	g = dict(g)
	g["ePoint"], g["eSize"] = enigma.ePoint, enigma.eSize
	try:
		exec((cod), g, l)
	finally:
		enigma.ePoint, enigma.eSize = vechi


class GUISkin:
	__module__ = __name__

	def __init__(self):
		self["Title"] = StaticText()
		self["ScreenPath"] = StaticText()
		self.onLayoutFinish = [ ]
		self.summaries = CList()
		self.instance = None
		self.desktop = None

	def createGUIScreen(self, parent, desktop, updateonly = False):
		self._creeazaComponente(parent, desktop, updateonly)
		for f in self.onLayoutFinish:
			# Skin code (applet) or a faulty function does not stop the receiver: log and continue.
			try:
				if type(f) is not type(self.close): # is this the best way to do this?
					_execApplet(f, globals(), locals())
				else:
					f()
			except Exception:
				print("[Skin] error in onLayoutFinish of %s:" % self.__class__.__name__)
				print_exc()

	@dupaCreareaComponentelor
	def _creeazaComponente(self, parent, desktop, updateonly = False):
		vazute = set()
		for val in self.renderer:
			if isinstance(val, GUIComponent):
				if id(val) in vazute:
					continue
				vazute.add(id(val))
				try:
					if not updateonly:
						val.GUIcreate(parent)
					if not val.applySkin(desktop, self):
						print("warning, skin is missing renderer", val, "in", self)
				except Exception as e:
					# An element from an external theme that cannot be rendered does not break the entire screen.
					if not self._elementTema(val, e):
						raise

		for key in self:
			val = self[key]
			if isinstance(val, GUIComponent):
				if id(val) in vazute:
					continue
				vazute.add(id(val))
				if not updateonly:
					val.GUIcreate(parent)
				depr = val.deprecationInfo
				if val.applySkin(desktop, self):
					if depr:
						print("WARNING: OBSOLETE COMPONENT '%s' USED IN SKIN. USE '%s' INSTEAD!" % (key, depr[0]))
						print("OBSOLETE COMPONENT WILL BE REMOVED %s, PLEASE UPDATE!" % (depr[1]))
				elif not depr:
					print("warning, skin is missing element", key, "in", self)

		for w in self.additionalWidgets:
			if not updateonly:
				w.instance = w.widget(parent)
				# w.instance.thisown = 0
			applyAllAttributes(w.instance, desktop, w.skinAttributes, self.scale)

		# HDSatelit: internet icon hidden from settings: its neighbors return to their pre-icon positions
		# (Components/HdsPictogramaBare; only screens with the icon have anything to move).
		try:
			from Components.HdsPictogramaBare import aseaza
			aseaza(self)
		except Exception:
			print_exc()

		# HDSatelit: channel logo on bars: its neighbors (Picon widget's neighbors attribute) move to the right only as long
		# as a real logo is visible (Components/HdsPiconBare; after the internet icon, so movements accumulate).
		try:
			from Components.HdsPiconBare import aseaza as aseazaSigla
			aseazaSigla(self)
		except Exception:
			print_exc()

		# HDSatelit: with enlarged text (Text size over 100%), labels on a line lower than the letters grow
		# (text stays in place), and fixed texts on a line that exceed their box fit (Components/HdsMarireText);
		# at 100% nothing is done
		# (TV only: front display screens, *Summary, have their own desktop and remain as is).
		try:
			from enigma import getDesktop
			tv = getDesktop(0).size()
			ds = desktop.size() if desktop is not None else tv
			if ds.width() == tv.width() and ds.height() == tv.height():
				from Components.HdsMarireText import potrivesteInaltimile, potrivesteEticheteleFixe
				potrivesteInaltimile(self)
				potrivesteEticheteleFixe(self)
		except Exception:
			print_exc()

		try:
			from Components.HdsRepornireModul import instaleaza
			instaleaza(self)
		except Exception:
			print_exc()

	def _elementTema(self, val, eroare):
		"""True when the screen comes from an external theme: the failed element is hidden and noted for the report."""
		import skin
		if getattr(self, "hdsSursaTema", None) not in skin.dosareSkinStraine:
			return False
		print("[Skin] %s: element %s: %s" % (self.__class__.__name__, val.__class__.__name__, eroare))
		print_exc()
		skin.notaTema(self.__class__.__name__, "lipsa", "%s: %s" % (val.__class__.__name__, str(eroare)[:100]))
		try:
			if val.instance is not None:
				val.instance.hide()
		except Exception:
			pass
		return True

	def deleteGUIScreen(self):
		# LOT2212A (RAS1312N, RAN1412Y): a plugin screen may keep its own rows in self.items (a list), which hides the
		# method of dict: closing it stopped enigma2 ("'list' object is not callable"). The dict methods are called directly.
		for (name, val) in list(dict.items(self)):
			if isinstance(val, GUIComponent):
				val.GUIdelete()

	def close(self):
		self.deleteGUIScreen()

	def createSummary(self):
		return None

	def addSummary(self, summary):
		self.summaries.append(summary)

	def removeSummary(self, summary):
		if summary in self.summaries:		# a screen whose opening failed has none yet
			self.summaries.remove(summary)

	# HDSatelit: screen title also kept as screenTitle, the name from other images; their plugins read it on any screen.
	screenTitle = ""

	def setTitle(self, title):
		if "Title" not in self:
			return
		self.screenTitle = title
		instance = getattr(self, "instance", None)
		if instance is not None:
			instance.setTitle(title)
		self["Title"].text = title
		summaries = getattr(self, "summaries", None)
		if summaries is not None:
			summaries.setTitle(title)

	def getTitle(self):
		return self["Title"].text

	title = property(getTitle, setTitle)

	def setDesktop(self, desktop):
		self.desktop = desktop

	def applySkin(self):
		z = 0
		baseres = (720, 576) # FIXME: a skin might have set another resolution, which should be the base res
		idx = 0
		skin_title_idx = -1
		title = self.title
		for (key, value) in self.skinAttributes:
			if key == "zPosition":
				z = int(value)
			elif key == "title":
				skin_title_idx = idx
				if title:
					self.skinAttributes[skin_title_idx] = ("title", title)
				else:
					self["Title"].text = value
					self.summaries.setTitle(value)
			elif key == "baseResolution":
				baseres = tuple([int(x) for x in value.split(',')])
			idx += 1
		self.scale = ((baseres[0], baseres[0]), (baseres[1], baseres[1]))

		if not self.instance:
			from enigma import eWindow
			self.instance = eWindow(self.desktop, z)
			# HDSatelit: one of our screens under another chosen skin (stilHds, set by skin.readSkin) takes the HDSatelit
			# window style before its elements are created (which take the window style): the background and colors remain ours.
			if getattr(self, "stilHds", False):
				import skin
				skin.puneStilHds(self.instance)

		if skin_title_idx == -1 and title:
			self.skinAttributes.append(("title", title))

		# we need to make sure flags and transparent come first (before size/decorations), and position comes last
		self.skinAttributes.sort(key=lambda a: {"flags": -3, "transparent": -2, "zPosition": -1, "position": 1}.get(a[0], 0))

		applyAllAttributes(self.instance, self.desktop, self.skinAttributes, self.scale)
		self.createGUIScreen(self.instance, self.desktop)


try:
	from Components.HdsMasuraTema import masoaraTema as _masoaraTema
except ImportError:
	pass
else:
	GUISkin.applySkin = _masoaraTema(GUISkin.applySkin)

try:
	from Tools.HdsCautareTema import peEcran as _peEcran
except ImportError:
	pass
else:
	GUISkin.applySkin = _peEcran(GUISkin.applySkin)

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['GUISkin.createGUIScreen'])
