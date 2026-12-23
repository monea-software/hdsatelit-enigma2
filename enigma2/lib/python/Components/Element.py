# Modified by moneasoftware.com and hdsatelit.com, 2026
import sys
from Tools.CList import CList
from traceback import print_exc
from functools import reduce

# errors already written to the log, as (class name, message): each one is logged once
_reportedErrors = set()

def reportElementError(element):
	key = (element.__class__.__name__, str(sys.exc_info()[1]))
	if key in _reportedErrors:
		return
	_reportedErrors.add(key)
	print("[Element] error in %s (the receiver keeps working):" % key[0])
	print_exc()

def notifyChanged(element):
	"""Skin observers without connection to the renderer chain or cursor."""
	callbacks = getattr(element, "onChanged", ())
	if isinstance(callbacks, (list, tuple)):
		for callback in tuple(callbacks):
			try:
				callback()
			except Exception:
				reportElementError(getattr(callback, "__self__", element))

# down                       up
# Render Converter Converter Source

# a bidirectional connection

def cached(f):
	name = f.__name__
	def wrapper(self):
		cache = self.cache
		if cache is None:
			return f(self)
		if name not in cache:
			cache[name] = (True, f(self))
		return cache[name][1]
	return wrapper

class ElementError(Exception):
    def __init__(self, message):
        self.msg = message

    def __str__(self):
        return self.msg

class Element(object):
	CHANGED_DEFAULT = 0   # initial "pull" state
	CHANGED_ALL = 1       # really everything changed
	CHANGED_CLEAR = 2     # we're expecting a real update soon. don't bother polling NOW, but clear data.
	CHANGED_SPECIFIC = 3  # second tuple will specify what exactly changed
	CHANGED_POLL = 4      # a timer expired

	SINGLE_SOURCE = True

	# MNV1812A (18.12.2026): a renderer marked so (Screens/Menu.py marks the labels and bars of every menu) is not updated
	# by Element.changed while it is hidden (suspended): it keeps the last message and Renderer.onShow gives it on
	# showing, so it pulls the state of that moment. One converter on a session source is shared by all the screens that
	# ask for the same thing (skin.py looks for it in downstream_elements): with the Pro theme every converter of the menu
	# panel had ~20 labels below it (the prepared main menu and the 19 reused submenus) and each push updated all of
	# them; on Viper 4K V20 showing a menu cost 60-75 ms of updates of hidden labels, and so did every service event.
	_hdsAmanabil = False
	# VIT2212A (22.12.2026): that walk through the sleeping labels was itself a cost: each converter of the Pro panel has 20-40 labels of hidden
	# menus below it and one or two of the bar, and noting "one more message" on every label made a quarter of the Python work of a
	# channel change. The sleeping ones now share one remembered message and are walked only once: _hdsTreji = (how many elements
	# were below, those that are updated, the shared message), None = to be found again. It is dropped whenever a marked one below
	# falls asleep or wakes up and whenever anything is linked or unlinked. _hdsVizTreji: the same for ConditionalShowHide, for
	# the widgets marked _hdsVizAmanabil.
	_hdsVizAmanabil = False
	_hdsTreji = None
	_hdsVizTreji = None

	def __init__(self):
		self.downstream_elements = CList()
		self.master = None
		self.sources = [ ]
		self.source = None
		self.__suspended = True
		self.cache = None
		self.onChanged = []

	def connectDownstream(self, downstream):
		self._hdsTreji = self._hdsVizTreji = None
		self.downstream_elements.append(downstream)
		if self.master is None:
			self.master = downstream
	
	def connectUpstream(self, upstream):
		assert not self.SINGLE_SOURCE or self.source is None
		self.sources.append(upstream)
		# self.source always refers to the last recent source added.
		self.source = upstream
		self.changed((self.CHANGED_DEFAULT,))
	
	def connect(self, upstream):
		self.connectUpstream(upstream)
		upstream.connectDownstream(self)

	# we disconnect from down to up
	def disconnectAll(self):
		# we should not disconnect from upstream if
		# there are still elements depending on us.
		assert len(self.downstream_elements) == 0, "there are still downstream elements left"

		# Sources don't have a source themselves. don't do anything here.
		for s in self.sources:
			s.disconnectDownstream(self)

		if self.source:
			# sources are owned by the Screen, so don't destroy them here.
			self.destroy()
		self.source = None
		self.sources = [ ]

	def disconnectDownstream(self, downstream):
		self._hdsTreji = self._hdsVizTreji = None
		self.downstream_elements.remove(downstream)
		if self.master == downstream:
			self.master = None
		
		if len(self.downstream_elements) == 0:
			self.disconnectAll()

	# default action: push downstream
	def changed(self, *args, **kwargs):
		self.cache = { }
		below = self.downstream_elements
		awake = self._hdsTreji
		if awake is None or awake[0] != len(below):
			kept = None
			# a converter or renderer that fails (for example from a newer skin) does not stop the others
			for element in below:
				try:
					# VIT2112A: read directly, no call: this line runs for every linked element at every event
					try:
						deferrable = element._hdsAmanabil
					except AttributeError:
						deferrable = False
					if deferrable:
						if element.__suspended:
							# hidden: updated when shown (Renderer.onShow)
							if kept is None:
								kept = [args, kwargs]
							element._hdsRamas = kept
							continue
						element._hdsRamas = None
					element.changed(*args, **kwargs)
				except Exception:
					reportElementError(element)
			# who does not hold the shared message is updated every time (also one that fell asleep during this walk)
			self._hdsTreji = (len(below), below if kept is None else [x for x in below if getattr(x, "_hdsRamas", None) is not kept], kept)
		elif kwargs or awake[2] is not None or len(args) != 1:
			kept = awake[2]
			if kept is not None:
				kept[0], kept[1] = args, kwargs
			for element in awake[1]:
				if self._hdsTreji is not awake and element not in below:
					continue  # unlinked by one of those before it
				try:
					element.changed(*args, **kwargs)
				except Exception:
					reportElementError(element)
		else:
			# nobody below belongs to a hidden menu: the live list, one argument and no dictionary built for each element
			what = args[0]
			for element in below:
				try:
					element.changed(what)
				except Exception:
					reportElementError(element)
		# VIT2112A: almost no element has observers (~750 empty calls at one channel change)
		try:
			observers = self.onChanged
		except AttributeError:
			observers = None
		if observers:
			notifyChanged(self)
		self.cache = None

	def setSuspend(self, suspended):
		changed = self.__suspended != suspended
		if not self.__suspended and suspended:
			self.doSuspend(1)
		elif self.__suspended and not suspended:
			self.doSuspend(0)
			
		self.__suspended = suspended
		if changed:
			# only the marked ones can be among those left out: showing the bar does not make the converters walk again
			if self._hdsAmanabil or self._hdsVizAmanabil:
				for s in self.sources:
					s._hdsTreji = s._hdsVizTreji = None
			for s in self.sources:
				s.checkSuspend()
	
	suspended = property(lambda self: self.__suspended, setSuspend)
	
	def checkSuspend(self):
		# same result as reduce(lambda x, y: x and y.__suspended, ..., True): first non-suspended element (its value),
		# otherwise the last one, or True without elements; loop stops at the first one, without a call on each element.
		suspendat = True
		for element in self.downstream_elements:
			suspendat = element.__suspended
			if not suspendat:
				break
		self.suspended = suspendat

	def doSuspend(self, suspend):
		pass

	def destroy(self):
		pass

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['Element.__init__', 'Element.changed'])
