# Modified by moneasoftware.com and hdsatelit.com, 2026
from time import monotonic as _monoton

# zap measurement (Components/HdsMasuraZap.py): duration of each screen tracking the service, in the window
# after a zap
try:
	from Components.HdsMasuraZap import masura as _masura
except Exception:
	_masura = None

# how many playback screens (InfoBarBase) are currently open; foreign plugins read it as a module name
# (from Components.ServiceEventTracker import InfoBarCount) to know if the channel bar has started
InfoBarCount = 0


def _pluginCazut(functie, eveniment):
	"""True when the error caught now comes from an external plugin (reported and written to log): loop continues."""
	try:
		from Components.HdsPluginExtern import ascultatorCazut
	except Exception:
		return False
	return ascultatorCazut("ServiceEventTracker.event(%d) -> %s" % (eveniment, getattr(functie, "__qualname__", None) or
		type(functie).__name__))


class InfoBarBase:
	# plugins that want to know when a playback screen opens
	onInfoBarOpened = []
	onInfoBarClosed = []

	@staticmethod
	def connectInfoBarOpened(functie):
		if functie not in InfoBarBase.onInfoBarOpened:
			InfoBarBase.onInfoBarOpened.append(functie)

	@staticmethod
	def disconnectInfoBarOpened(functie):
		if functie in InfoBarBase.onInfoBarOpened:
			InfoBarBase.onInfoBarOpened.remove(functie)

	@staticmethod
	def connectInfoBarClosed(functie):
		if functie not in InfoBarBase.onInfoBarClosed:
			InfoBarBase.onInfoBarClosed.append(functie)

	@staticmethod
	def disconnectInfoBarClosed(functie):
		if functie in InfoBarBase.onInfoBarClosed:
			InfoBarBase.onInfoBarClosed.remove(functie)

	def __init__(self, steal_current_service = False):
		global InfoBarCount
		InfoBarCount += 1
		if steal_current_service:
			ServiceEventTracker.setActiveInfoBar(self, None, None)
		else:
			nav = self.session.nav
			ServiceEventTracker.setActiveInfoBar(self, not steal_current_service and nav.getCurrentService(), nav.getCurrentlyPlayingServiceReference())
		self.onClose.append(self.__close)
		for functie in list(InfoBarBase.onInfoBarOpened):
			functie(self)

	def __close(self):
		global InfoBarCount
		InfoBarCount = max(0, InfoBarCount - 1)
		ServiceEventTracker.popActiveInfoBar()
		for functie in list(InfoBarBase.onInfoBarClosed):
			functie(self)

class ServiceEventTracker:
	"""Tracks service events into a screen"""
	InfoBarStack = [ ]
	InfoBarStackSize = 0
	oldServiceStr = None
	# from the beginning: a plugin that follows the channel may open its screen before the channel bar, the first one to set it (reports 4907 and 4909,
	# five starts in a row)
	oldRef = None
	EventMap = { }
	navcore = None

	@staticmethod
	def event(evt):
		set = ServiceEventTracker
		func_list = set.EventMap.setdefault(evt, [])
		if func_list:
			nav = set.navcore
			cur_ref = nav.getCurrentlyPlayingServiceReference()
			old_service_running = set.oldRef and cur_ref and cur_ref == set.oldRef
			if old_service_running:
				service = nav.getCurrentService()          # none between two channels
				old_service_running = service is not None and set.oldServiceStr == service.getPtrString()
			if not old_service_running and set.oldServiceStr:
				set.oldServiceStr = None
				set.oldRef = None
			ssize = set.InfoBarStackSize
			stack = set.InfoBarStack
			m = _masura
			activ = m is not None and m.activ()
			for func in func_list:
				if (func[0] or  # let pass all events to screens not derived from InfoBarBase
					(not old_service_running and ssize > 0 and stack[ssize-1] == func[1]) or # let pass events from currently running service just to current active screen (derived from InfoBarBase)
					(old_service_running and ssize > 1 and stack[ssize-2] == func[1])): # let pass events from old running service just to previous active screen (derived from InfoBarBase) a
					# crashed external plugin no longer stops subsequent screens (HdsPluginExtern.ascultatorCazut)
					a = _monoton() if activ else 0
					try:
						func[2]()
					except Exception:
						if not _pluginCazut(func[2], evt):
							raise
					if activ:
						m.ascultator(evt, func[2], _monoton() - a, ecran=True)

	@staticmethod
	def setActiveInfoBar(infobar, old_service, old_ref):
		set = ServiceEventTracker
		set.oldRef = old_ref
		set.oldServiceStr = old_service and old_service.getPtrString()
		assert infobar not in set.InfoBarStack, "FATAL: Infobar '" + str(infobar) + "' is already active!"
		set.InfoBarStack.append(infobar)
		set.InfoBarStackSize += 1
#		print "ServiceEventTracker set active '" + str(infobar) + "'"

	@staticmethod
	def hdsPreiaServiciul():
		"""The screen removed from the stack left the running service to the screen at its top: movie player closed by a channel
		started over the movie (Screens/InfoBar.py) and separate radio list closed on the station started
		from it (Screens/ChannelSelection.py, ChannelSelectionRadio). popActiveInfoBar keeps the running service as the
		old service (oldRef), for the moment between closing and starting the previous service; when the service
		remains, its events reached no one with a single screen in the stack (channel bar) until the next zap. From
		now on, the service belongs to the top screen, as after a zap. The closed screen received the start events,
		so the bar chooses the sound and subtitle again (InfoBarSubtitleSupport.hdsAlegeDinNou)."""
		set = ServiceEventTracker
		set.oldRef = None
		set.oldServiceStr = None

	@staticmethod
	def popActiveInfoBar():
		set = ServiceEventTracker
		stack = set.InfoBarStack
		if set.InfoBarStackSize:
			nav = set.navcore
			set.InfoBarStackSize -= 1
			del stack[set.InfoBarStackSize]
			old_service = nav.getCurrentService()
			set.oldServiceStr = old_service and old_service.getPtrString()
			set.oldRef = nav.getCurrentlyPlayingServiceReference()
#			if set.InfoBarStackSize:
#				print "ServiceEventTracker reset active '" + str(stack[set.InfoBarStackSize-1]) + "'"

	def __init__(self, screen, eventmap):
		self.__screen = screen
		self.__eventmap = eventmap
		self.__passall = not isinstance(screen, InfoBarBase) # let pass all events to screens not derived from InfoBarBase
		EventMap = ServiceEventTracker.EventMap
		if not len(EventMap):
			screen.session.nav.event.append(ServiceEventTracker.event)
			ServiceEventTracker.navcore = screen.session.nav
		EventMap = EventMap.setdefault
		for x in eventmap.items():
			EventMap(x[0], []).append((self.__passall, screen, x[1]))
		screen.onClose.append(self.__del_event)

	def __del_event(self):
		EventMap = ServiceEventTracker.EventMap.setdefault
		for x in self.__eventmap.items():
			EventMap(x[0], []).remove((self.__passall, self.__screen, x[1]))
