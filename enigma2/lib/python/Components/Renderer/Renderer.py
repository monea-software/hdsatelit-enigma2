from Components.GUIComponent import GUIComponent
from Components.Element import Element

class Renderer(GUIComponent, Element):
	# MNV1812A: last message not delivered while hidden (Element._hdsAmanabil), given on showing
	_hdsRamas = None
	# MNV1812B: marked by Screens/Menu.py on EVERY renderer of a menu (labels, bars, pictures, fixed labels, lists): it
	# falls asleep only at the next turn of the main loop (see _amanaAdormirea below)
	_hdsAdormireAmanata = False

	def __init__(self):
		Element.__init__(self)
		GUIComponent.__init__(self)

	def onShow(self):
		# hidden a moment ago by a menu-to-menu passage: it never fell asleep
		_adormiri.pop(id(self), None)
		self.suspended = False
		# VIT2212A: marked by Screens/Menu.py on the four simple renderers: ConditionalShowHide does not set their visibility while they sleep
		if self._hdsVizAmanabil:
			sursa = self.source
			if getattr(sursa, "_hdsVizAmanata", False):
				sursa.hdsVizibilLaTrezire(self)
		ramas = self._hdsRamas
		if ramas is not None:
			# a push received while waking (the converter refreshes itself) already cleared it
			self._hdsRamas = None
			try:
				self.changed(*ramas[0], **ramas[1])
			except Exception:
				from Components.Element import reportElementError
				reportElementError(self)

	def onHide(self):
		if self._hdsAdormireAmanata and _amanaAdormirea(self):
			return
		self.suspended = True

	def disconnectAll(self):
		# a menu closed before its postponed falling asleep (Session.close: the delay timer comes before ours) falls asleep
		# now, while still linked: the shared converter learns that one label fewer is awake (otherwise it could stay awake
		# and keep polling with nothing shown)
		if _adormiri.pop(id(self), None) is not None:
			self.suspended = True
		Element.disconnectAll(self)

	# Link to the source with a single text request (TSR, MI7: Label and the text renderers of external skins). The
	# downstream link is made before the request, so when the first request raises (a skin converter that fails in
	# getText, for example one given an argument it does not know), the link is undone before the error goes up:
	# readSkin then skips the widget and nothing is left that the converter would call later (its Poll timer, from C++).
	# This is the end state of Element.connect, where the request came before connectDownstream (0.7.6 and OE-Alliance).
	# Only lists in RAM are touched.
	def connectSingleRequest(self, source):
		assert not self.SINGLE_SOURCE or self.source is None
		self.sources.append(source)
		self.source = source
		source.connectDownstream(self)
		try:
			self.changed((self.CHANGED_DEFAULT,))
		except Exception:
			undoDownstream(source, self)
			raise


# MNV1812A (18.12.2026): the labels of a menu (Element._hdsAmanabil, marked by Screens/Menu.py) fall asleep only at the
# next turn of the main loop, not at hide. MNV1812B (18.12.2026): every renderer of a menu (_hdsAdormireAmanata), not
# only the labels: with labels only, the converters under pictures and fixed labels (network icon, signal, SNR, IPTV
# state) still fell asleep and woke up at every passage; measured on Viper 4K V20, Pro: showing a submenu spent 37 of its
# 40 ms in waking the panel (Renderer.onShow, sonda /tmp/mnu-sonda-exec). From a menu to a submenu (and back) the session hides one screen before it
# shows the other (pushCurrent; on close the other comes on the delay timer started before); the Pro panel converters,
# shared by all menus, fell asleep with the first and woke up with the second, recomputing everything (frontend, EPG,
# receiver) at every passage. Now the second one finds them awake.
# MNV1812B: not at the next turn but ADORMIRE_DUPA_MS after the last hiding: with 0 ms the timer (started at the hiding,
# before the new screen invalidated its widgets) ran before the drawing and put 10-25 ms of falling asleep (SE, Pro) between
# the key and the picture; now the falling asleep comes after the drawing, and quick passages (menu, submenu, back) do not
# put anything to sleep at all. The converters stay awake at most this long after the last menu is closed.
ADORMIRE_DUPA_MS = 1000
_adormiri = {}
_ceasAdormiri = [None]


def _amanaAdormirea(randator):
	"""-> True when the falling asleep was postponed to the next turn of the loop (False without enigma: at once)."""
	ceas = _ceasAdormiri[0]
	if ceas is False:
		return False
	if ceas is None:
		try:
			from enigma import eTimer
		except ImportError:
			_ceasAdormiri[0] = False
			return False
		ceas = _ceasAdormiri[0] = eTimer()
		ceas.callback.append(_adoarme)
	_adormiri[id(randator)] = randator
	ceas.start(ADORMIRE_DUPA_MS, True)
	return True


# MNV1812B: at most this many renderers fall asleep in one turn of the loop, the rest at the next turn: on Viper 4K V20
# one renderer costs 0.2-0.4 ms (its converters and their sources look for an awake element), and 57-114 at once held
# the loop 11-43 ms, so a key pressed just then waited for all of them; now it waits at most one slice
ADORMIRE_FELIE = 16


def _adoarme():
	for _i in range(ADORMIRE_FELIE):
		if not _adormiri:
			return
		_cheie, randator = _adormiri.popitem()
		try:
			randator.suspended = True
		except Exception:
			from Components.Element import reportElementError
			reportElementError(randator)
	ceas = _ceasAdormiri[0]
	if _adormiri and ceas:
		ceas.start(0, True)


def undoDownstream(source, element):
	"""Remove element from the downstream list of source without disconnectDownstream (that one would disconnect and
	destroy a converter left without downstream elements, which Element.connect never did)."""
	try:
		while element in source.downstream_elements:
			source.downstream_elements.remove(element)
		if source.master is element:
			source.master = None
	except Exception:
		pass
