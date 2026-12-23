# Modified by moneasoftware.com and hdsatelit.com, 2026
from .Source import Source
from Components.Element import cached

class List(Source, object):
	"""The datasource of a listbox. Currently, the format depends on the used converter. So
if you put a simple string list in here, you need to use a StringList converter, if you are
using a "multi content list styled"-list, you need to use the StaticMultiList converter, and
setup the "fonts". 

This has been done so another converter could convert the list to a different format, for example
to generate HTML."""
	def __init__(self, list = [ ], enableWrapAround = False, item_height = 25, fonts = [ ], templateName = None, indexNames = None):
		Source.__init__(self)
		self.__list = list
		self.onSelectionChanged = [ ]
		self.item_height = item_height
		self.fonts = fonts
		self.disable_callbacks = False
		self.enableWrapAround = enableWrapAround
		self.__style = "default" # style might be an optional string which can be used to define different visualisations in the
		# skin lists drawn from an XML template (themes and plugins written for the OE-Alliance standard, FileCommander):
		# indexNames = row column names ({"PathName": 17, ...}) used by <template> from skin; templateName = requested
		# template (<template name=...>, default "Default"); see Components/Converter/XmlMultiContent.py
		self.indexNames = indexNames or {}
		self.templateName = templateName
		self.navigareAutomata = True
		self.connectedGuiElement = None

	def setConnectedGuiElement(self, element):
		"""Drawn element, required by OE-Alliance theme paginators."""
		self.connectedGuiElement = element

	def enableAutoNavigation(self, enabled):
		"""In other images, the drawn list then leaves the screen arrows. With us, the native list cannot be detached from
		Python; arrows reach the screen's NavigationActions map (Components/ActionMap.py) first anyway, so only the
		choice remains here."""
		self.navigareAutomata = bool(enabled)

	def setList(self, list):
		self.__list = list
		self.changed((self.CHANGED_ALL,))

	list = property(lambda self: self.__list, setList)

	def entry_changed(self, index):
		if not self.disable_callbacks:
			self.downstream_elements.entry_changed(index)

	def modifyEntry(self, index, data):
		self.__list[index] = data
		self.entry_changed(index)

	def count(self):
		return len(self.__list)

	def selectionChanged(self, index):
		if self.disable_callbacks:
			return

		# update all non-master targets
		for x in self.downstream_elements:
			if x is not self.master:
				x.index = index

		for x in self.onSelectionChanged:
			x()

	@cached
	def getCurrent(self):
		# HDSatelit: a theme without a list for the source (only a converter like StringListSelection, which has no current) no longer
		# stops the interface at OK: nothing is chosen.
		return self.master is not None and getattr(self.master, "current", None)

	current = property(getCurrent)

	def setIndex(self, index):
		if self.master is not None:
			self.master.index = index
			self.selectionChanged(index)

	@cached
	def getIndex(self):
		if self.master is not None:
			return getattr(self.master, "index", None)
		else:
			return None

	setCurrentIndex = setIndex

	index = property(getIndex, setIndex)
	
	def _moveBy(self, step):
		# A populated source can have only a summary or a converter waiting for its renderer.
		count = self.count()
		if not count:
			return
		index = self.getIndex()
		if index is None:
			return
		target = index + step
		if not 0 <= target < count:
			if not self.enableWrapAround:
				return
			target = 0 if step > 0 else count - 1
		self.setIndex(target)

	def selectNext(self):
		self._moveBy(1)

	def selectPrevious(self):
		self._moveBy(-1)

	# Same as on MenuList: plugins call self["list"].down() regardless of list type.
	def up(self):
		if self.master is not None and self.count():
			self.selectPrevious()

	def down(self):
		if self.master is not None and self.count():
			self.selectNext()

	def _instanta(self):
		"""List widget: source -> converter -> render."""
		x = self.master
		while x is not None and getattr(x, "instance", None) is None:
			x = getattr(x, "master", None)
		return x.instance if x is not None else None

	def _muta(self, directie):
		instanta = self._instanta()
		if instanta is not None:
			instanta.moveSelection(getattr(instanta, directie))

	def pageUp(self):
		self._muta("pageUp")

	def pageDown(self):
		self._muta("pageDown")

	def top(self):
		if self.master is not None and self.count():
			self.index = 0

	def bottom(self):
		if self.master is not None and self.count():
			self.index = self.count() - 1

	goTop = moveTop = top
	goBottom = moveBottom = bottom
	goLineUp = moveUp = selectPreviousEntry = up
	goLineDown = moveDown = selectNextEntry = down
	goPageUp = pageUp
	goPageDown = pageDown

	def getCurrentIndex(self):
		return self.getIndex()

	getSelectionIndex = getSelectedIndex = getCurrentIndex

	def getList(self):
		return self.__list

	def selectionEnabled(self, enabled):
		instanta = self._instanta()
		if instanta is not None:
			instanta.setSelectionEnable(enabled)

	@cached
	def getStyle(self):
		return self.__style

	def setStyle(self, style):
		if self.__style != style:
			self.__style = style
			self.changed((self.CHANGED_SPECIFIC, "style"))

	style = property(getStyle, setStyle)

	# HDSatelit: source names from other images: mode = style, template (requested template, kept), visible/show/hide on the drawn
	# list (GUI element linked to source), without effect when the list is not yet on screen.
	mode = property(getStyle, setStyle)

	def getMode(self):
		return self.style

	def setMode(self, mode):
		self.setStyle(mode)

	def getTemplate(self):
		"""Name of <template> chosen from skin (XmlMultiContent): the one set, then templateName, then "Default" as in standard."""
		return self.__dict__.get("_hdsSablon") or self.templateName or "Default"

	def setTemplate(self, template):
		if self.__dict__.get("_hdsSablon") != template:
			self.__dict__["_hdsSablon"] = template
			self.changed((self.CHANGED_SPECIFIC, "template"))

	template = property(getTemplate, setTemplate)

	def _instantaGui(self):
		"""First GUI element (renderer) linked under the source, through converters; None when the list is not on screen."""
		de_vazut = list(getattr(self, "downstream_elements", ()))
		vazute = 0
		while de_vazut and vazute < 32:
			el = de_vazut.pop(0)
			vazute += 1
			inst = getattr(el, "instance", None)
			if inst is not None:
				return inst
			de_vazut.extend(getattr(el, "downstream_elements", ()))
		return None

	def show(self):
		inst = self._instantaGui()
		if inst is not None:
			inst.show()

	def hide(self):
		inst = self._instantaGui()
		if inst is not None:
			inst.hide()

	def getVisible(self):
		inst = self._instantaGui()
		try:
			return bool(inst.isVisible()) if inst is not None else False
		except AttributeError:
			return False

	def setVisible(self, visible):
		self.show() if visible else self.hide()

	visible = property(getVisible, setVisible)

	def updateList(self, list):
		"""Keeps the selection at the same length; otherwise replaces the list."""
		if len(list) != len(self.__list):
			# Plugins can rebuild the menu with more or fewer rows.
			self.setList(list)
			return
		old_index = self.index
		self.disable_callbacks = True
		self.list = list
		self.index = old_index
		self.disable_callbacks = False
