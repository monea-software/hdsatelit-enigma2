# Modified by moneasoftware.com and hdsatelit.com, 2026

notifications = [ ]

notificationAdded = [ ]

# notifications which are currently on screen (and might be closed by similiar notifications)
current_notifications = [ ]

def __AddNotification(fnc, screen, id, *args, **kwargs):
	notifications.append((fnc, screen, args, kwargs, id))
	for x in notificationAdded:
		x()

def AddNotification(screen, *args, **kwargs):
	AddNotificationWithCallback(None, screen, *args, **kwargs)

def AddNotificationWithCallback(fnc, screen, *args, **kwargs):
	__AddNotification(fnc, screen, None, *args, **kwargs)

def AddNotificationWithID(id, screen, *args, **kwargs):
	__AddNotification(None, screen, id, *args, **kwargs)

def AddModalNotification(text, timeout=-1, default=True, typeIcon=None, windowTitle=None, callback=None, type=None, **kwargs):
	"""HDSatelit: the name requested by plugins of other images: a question (MessageBox) in the notification queue, the response to the callback"""
	from Screens.MessageBox import MessageBox
	if type is None:
		type = typeIcon if typeIcon is not None else MessageBox.TYPE_YESNO
	kwargs.update(timeout=timeout, default=default, typeIcon=typeIcon, windowTitle=windowTitle)
	AddNotificationWithCallback(callback, MessageBox, text, type, **kwargs)

# we don't support notifications with callback and ID as this
# would require manually calling the callback on cancelled popups.

def RemovePopup(id):
	# remove similiar notifications
	print("RemovePopup, id =", id)
	for x in notifications:
		if x[4] and x[4] == id:
			print("(found in notifications)")
			notifications.remove(x)

	for x in current_notifications:
		if x[0] == id:
			print("(found in current notifications)")
			x[1].close()

from Screens.MessageBox import MessageBox

# options: what else MessageBox receives (title, type, points)
def AddPopup(text, type, timeout, id = None, **optiuni):
	if id == "ZapError":
		optiuni["hdsMeniu"] = True
	if id is not None:
		RemovePopup(id)
	print("AddPopup, id =", id)
	AddNotificationWithID(id, MessageBox, text = text, type = type, timeout = timeout, close_on_any_key = True, **optiuni)


def AddPopupAcum(session, text, type, timeout, dupa_ms=300):
	"""HDSatelit (ANT0712A): a line of information over the current screen, whatever it may be. AddPopup waits for the InfoBar
	(InfoBarNotifications), so from a menu the line appeared only upon returning to the program. It opens after dupa_ms, so
	that the screen that is just closing has left; without a session, or if opening does not work now, it remains AddPopup."""
	if session is None:
		AddPopup(text, type, timeout)
		return

	def deschide():
		try:
			session.open(MessageBox, text=text, type=type, timeout=timeout, close_on_any_key=True)
		except Exception as e:
			print("[Notifications] randul de informatie: %r" % (e,))
			AddPopup(text, type, timeout)
	try:
		from twisted.internet import reactor
		reactor.callLater(max(0, dupa_ms) / 1000.0, deschide)
	except Exception as e:
		print("[Notifications] randul de informatie, fara reactor: %r" % (e,))
		AddPopup(text, type, timeout)


# ---------------------------------------------------------------------------------------------------------------------
# Names requested by plugins written for other Enigma2 images (OEA4, 11.11.2026). All pass through the queue above;
# nothing that exists changes.
ICON_DEFAULT = 0


def AddNotificationWithIDCallback(fnc, id, screen, *args, **kwargs):
	__AddNotification(fnc, screen, id, *args, **kwargs)


def AddNotificationWithUniqueIDCallback(fnc, id, screen, *args, **kwargs):
	"""Only one pending notification with the same id (the second is lost, with its call)."""
	for x in notifications:
		if x[4] and x[4] == id:
			return
	__AddNotification(fnc, screen, id, *args, **kwargs)


def AddNotificationParentalControl(fnc, screen, *args, **kwargs):
	AddNotificationWithCallback(fnc, screen, *args, **kwargs)


def AddPopupWithCallback(fnc, text, type, timeout, id=None):
	if id is not None:
		RemovePopup(id)
	AddNotificationWithIDCallback(fnc, id, MessageBox, text=text, type=type, timeout=timeout, close_on_any_key=False)


def isPendingOrVisibleNotificationID(id):
	return any(x[4] == id for x in notifications) or any(x[0] == id for x in current_notifications)


def showInfo(text, timeout=4):
	AddPopup(text, MessageBox.TYPE_INFO, timeout)


def showWarning(text, timeout=5):
	AddPopup(text, MessageBox.TYPE_WARNING, timeout)


def showError(text, timeout=5):
	AddPopup(text, MessageBox.TYPE_ERROR, timeout)


class NotificationCenter:
	"""What plugins call on notificationCenter (response message, information, warning, error); for us, everything
	goes through the notification queue above."""
	def __init__(self):
		self.session = None

	def setup(self, session):
		self.session = session

	def addModalNotification(self, text, timeout=-1, list=None, default=True, typeIcon=None, windowTitle=None, callback=None):
		AddModalNotification(text, timeout=timeout, default=default, typeIcon=typeIcon, windowTitle=windowTitle, callback=callback)

	def showInfo(self, text, timeout=4):
		showInfo(text, timeout)

	def showWarning(self, text, timeout=5):
		showWarning(text, timeout)

	def showError(self, text, timeout=5):
		showError(text, timeout)


notificationCenter = NotificationCenter()


class _CoadaNotificarilor:
	"""notificationQueue: the older form of the queue, used by EPGRefresh, EPGBackup, AutoTimer and Growlee
	(registerDomain at boot, queue/current/addedCB at read). Domains are remembered; notifications go into the same queue."""
	def __init__(self):
		self.domains = {}

	def registerDomain(self, id, name, deferred_callable=False):
		self.domains.setdefault(id, {"name": name, "deferred_callable": deferred_callable})

	@property
	def queue(self):
		return notifications

	@property
	def current(self):
		return current_notifications

	@property
	def addedCB(self):
		return notificationAdded

	def isPendingOrVisibleID(self, id):
		return isPendingOrVisibleNotificationID(id)


notificationQueue = _CoadaNotificarilor()
