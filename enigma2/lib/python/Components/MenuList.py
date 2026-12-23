# Modified by moneasoftware.com and hdsatelit.com, 2026
from .HTMLComponent import HTMLComponent
from .GUIComponent import GUIComponent

from enigma import eListboxPythonStringContent, eListbox
from functools import wraps


_constructiiEcran = []


def dupaCreareaComponentelor(functie):
	"""Initial selection sees all screen components, including those created after the list."""
	@wraps(functie)
	def creeaza(*args, **kwargs):
		asteptate = []
		_constructiiEcran.append(asteptate)
		try:
			rezultat = functie(*args, **kwargs)
		finally:
			_constructiiEcran.pop()
		# A failed build does not deliver selections for an incomplete screen.
		for anunta in asteptate:
			anunta()
		return rezultat
	return creeaza

class MenuList(HTMLComponent, GUIComponent):
	def __init__(self, list, enableWrapAround=False, content=eListboxPythonStringContent):
		GUIComponent.__init__(self)
		self.onSelectionChanged = [ ]
		self._hdsSelectionToken = object()
		self._hdsSelectionWidget = None
		self._hdsSelectionCallback = None
		self._hdsSelectionCreating = False
		self._hdsSelectionPending = 0
		self.enableWrapAround = enableWrapAround
		self.list = list
		self.l = content()
		self.l.setList(self.list)

	def getCurrent(self):
		return self.l.getCurrentSelection()

	GUI_WIDGET = eListbox

	def GUIcreate(self, parent):
		# Subclasses can finish layout of the selection after base postWidgetCreate.
		self._hdsSelectionCreating = True
		try:
			GUIComponent.GUIcreate(self, parent)
		finally:
			if "_hdsSelectionCreating" in self.__dict__:
				self._hdsSelectionCreating = False
		token = self.__dict__.get("_hdsSelectionToken")
		if token is None:
			return
		pending = self._hdsSelectionPending
		self._hdsSelectionPending = 0
		for unused in range(pending):
			if self.__dict__.get("_hdsSelectionToken") is not token:
				break
			self._anuntaSelectia()

	def _anuntaSelectia(self):
		token = self.__dict__.get("_hdsSelectionToken")
		if token is None:
			return
		def anunta():
			if self.__dict__.get("_hdsSelectionToken") is token:
				self.selectionChanged()
		if _constructiiEcran:
			_constructiiEcran[-1].append(anunta)
		else:
			anunta()

	def postWidgetCreate(self, instance):
		if self.enableWrapAround:
			instance.setWrapAround(True)
		if hasattr(instance, "setScrollMargin"):
			from Components.Renderer.Listbox import margineDerulare  # Here, not at load: ConfigList loads even without GUI
			instance.setScrollMargin(margineDerulare())
		self._hdsSelectionToken = object()
		token = self._hdsSelectionToken
		self._hdsSelectionWidget = instance
		# The first frame keeps the name recognized by selection error handling.
		def selectionChanged():
			if self.__dict__.get("_hdsSelectionToken") is not token:
				return
			if self._hdsSelectionCreating:
				self._hdsSelectionPending += 1
			else:
				self._anuntaSelectia()
		self._hdsSelectionCallback = selectionChanged
		instance.selectionChanged.get().append(selectionChanged)
		# Attachment can notify immediately, including closing from a listener.
		instance.setContent(self.l)

	def preWidgetRemove(self, instance):
		self._hdsSelectionToken = None
		self._hdsSelectionWidget = None
		self._hdsSelectionPending = 0
		callback = self._hdsSelectionCallback
		self._hdsSelectionCallback = None
		instance.selectionChanged.get().remove(callback)
		instance.setContent(None)

	def destroy(self):
		instance = self.__dict__.get("_hdsSelectionWidget")
		if instance is not None:
			MenuList.preWidgetRemove(self, instance)
		GUIComponent.destroy(self)

	def selectionChanged(self):
		token = self.__dict__.get("_hdsSelectionToken")
		if token is None:
			return
		listeners = self.onSelectionChanged
		for f in tuple(listeners):
			# A teardown, recreation, or destruction stops the old notification.
			if self.__dict__.get("_hdsSelectionToken") is not token or self.__dict__.get("onSelectionChanged") is not listeners:
				break
			if f in listeners:
				f()

	def getSelectionIndex(self):
		return self.l.getCurrentSelectionIndex()

	def getSelectedIndex(self):
		return self.l.getCurrentSelectionIndex()

	def setList(self, list):
		self.list = list
		self.l.setList(self.list)

	def moveToIndex(self, idx):
		if self.instance is not None:
			self.instance.moveSelectionTo(idx)

	def pageUp(self):
		if self.instance is not None:
			self.instance.moveSelection(self.instance.pageUp)

	def pageDown(self):
		if self.instance is not None:
			self.instance.moveSelection(self.instance.pageDown)

	def up(self):
		if self.instance is not None:
			self.instance.moveSelection(self.instance.moveUp)

	def down(self):
		if self.instance is not None:
			self.instance.moveSelection(self.instance.moveDown)

	def top(self):
		if self.instance is not None:
			self.instance.moveSelection(self.instance.moveTop)

	def bottom(self):
		if self.instance is not None:
			self.instance.moveSelection(self.instance.moveEnd)

	# name from other images.
	moveUp = goLineUp = up
	moveDown = goLineDown = down
	goPageUp = pageUp
	goPageDown = pageDown
	moveTop = goTop = top
	moveBottom = goBottom = bottom
	getCurrentIndex = getSelectedIndex

	def setCurrentIndex(self, idx):
		self.moveToIndex(idx)

	# HDSatelit: the rest of the names from other images of the list (plugins written for them): current/index properties,
	# heads and pages (goFirst/goLast/goLeft/goRight; for vertical list, left/right = one page), top row of the window
	# and a row changed on the spot; an older
	# subclass that keeps its own self.current / self.index (before properties) keeps them: what it sets is
	# read back; otherwise current is the chosen row, and index moves the cursor, as in other images.
	def _getCurrentOea(self):
		return self.__dict__["_hdsCurentPus"] if "_hdsCurentPus" in self.__dict__ else self.getCurrent()

	def _setCurrentOea(self, valoare):
		self.__dict__["_hdsCurentPus"] = valoare

	def _getIndexOea(self):
		if self.instance is None and "_hdsIndexPus" in self.__dict__:
			return self.__dict__["_hdsIndexPus"]
		return self.getSelectedIndex()

	def _setIndexOea(self, idx):
		if self.instance is None:
			self.__dict__["_hdsIndexPus"] = idx
		else:
			self.moveToIndex(idx)

	current = property(_getCurrentOea, _setCurrentOea)
	index = property(_getIndexOea, _setIndexOea)
	goFirst = top
	goLast = bottom
	goLeft = pageUp
	goRight = pageDown

	def getTopIndex(self):
		return self.instance.getTopIndex() if self.instance is not None and hasattr(self.instance, "getTopIndex") else -1

	def setTopIndex(self, idx):
		if self.instance is not None and hasattr(self.instance, "setTopIndex"):
			self.instance.setTopIndex(idx)

	def updateEntry(self, idx, data):
		if self.list and 0 <= idx < len(self.list):
			self.list[idx] = data
			if hasattr(self.l, "updateEntry"):
				self.l.updateEntry(idx, data)
			else:
				vechi = self.getSelectedIndex()
				self.l.setList(self.list)
				self.moveToIndex(vechi)

	def getList(self):
		return self.list

	def count(self):
		return len(self.list)

	def selectionEnabled(self, enabled):
		if self.instance is not None:
			self.instance.setSelectionEnable(enabled)

	def enableAutoNavigation(self, enabled):
		"""Plugins written for other images (FileCommander) stop their own list navigation this way and move the cursor from their
		NavigationActions map. With us, the native list cannot be detached from Python; the NavigationActions map is linked
		before it (Components/ActionMap.py), so only the choice remains here."""
		self.navigareAutomata = bool(enabled)

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['MenuList.postWidgetCreate'])
