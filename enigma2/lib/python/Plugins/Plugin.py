# Modified by moneasoftware.com and hdsatelit.com, 2026
from Components.config import ConfigSubsection, config
from inspect import Parameter, signature
from os.path import isfile
from traceback import print_exc
from Tools.LoadPixmap import LoadPixmap

config.plugins = ConfigSubsection()

_POZITIONALE = (Parameter.POSITIONAL_ONLY, Parameter.POSITIONAL_OR_KEYWORD)
_PE_NUME = (Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY)

class PluginDescriptor:
	"""An object to describe a plugin."""
	
	# where to list the plugin. Note that there are different call arguments,
	# so you might not be able to combine them.
	
	# supported arguments are:
	#   session
	#   servicereference
	#   reason
	
	# you have to ignore unknown kwargs!
	
	# reason at start/stop (WHERE_AUTOSTART, WHERE_SESSIONSTART), with name instead of 0 and 1
	REASON_START = 0
	REASON_STOP = 1

	# argument: session
	WHERE_EXTENSIONSMENU = 0
	WHERE_MAINMENU = 1
	WHERE_PLUGINMENU  = 2
	# argument: session, serviceref (currently selected)
	WHERE_MOVIELIST = 3
	# argument: menuid. Fnc must return list with menuitems (4-tuple of name, fnc to call, entryid or None, weight or None)
	WHERE_MENU = 4
	
	# reason (0: start, 1: end)
	WHERE_AUTOSTART = 5
	
	# start as wizard. In that case, fnc must be tuple (priority,class) with class being a screen class!
	WHERE_WIZARD = 6
	
	# like autostart, but for a session. currently, only session starts are 
	# delivered, and only on pre-loaded plugins
	WHERE_SESSIONSTART = 7
	
	# start as teletext plugin. arguments: session, serviceref
	WHERE_TELETEXT = 8
	
	# file-scanner, fnc must return a list of Scanners
	WHERE_FILESCAN = 9
	
	# fnc must take an interface name as parameter and return None if the plugin supports an extended setup
	# or return a function which is called with session and the interface name for extended setup of this interface
	WHERE_NETWORKSETUP = 10
	
	# show up this plugin (or a choicebox with all of them) for long INFO keypress
	# or return a function which is called with session and the interface name for extended setup of this interface
	WHERE_EVENTINFO = 11

	# reason (True: Networkconfig read finished, False: Networkconfig reload initiated )
	WHERE_NETWORKCONFIG_READ = 12

	WHERE_AUDIOMENU = 13

	# fnc 'SoftwareSupported' or  'AdvancedSoftwareSupported' must take a parameter and return None
	# if the plugin should not be displayed inside Softwaremanger or return a function which is called with session
	# and 'None' as parameter to call the plugin from the Softwaremanager menus. "menuEntryName" and "menuEntryDescription"
	# should be provided to name and describe the new menu entry.
	WHERE_SOFTWAREMANAGER = 14

	# locations from other images: a plugin that requests them loads, and its entry does not appear where the image does not look for them
	WHERE_CHANNEL_CONTEXT_MENU = 15
	WHERE_RECORDTIMER = 16
	WHERE_PLAYSERVICE = 17
	WHERE_INFOBARLOADED = 18
	WHERE_SATCONFIGCHANGED = 19
	WHERE_SERVICESCAN = 20
	WHERE_EXTENSIONSINGLE = 21
	WHERE_BUTTONSETUP = 22
	WHERE_INFOBAR_SCREEN = 23
	WHERE_SECONDINFOBAR_SCREEN = 24
	WHERE_NETWORKMOUNTS = 25
	WHERE_SKINCHANGE = 26
	WHERE_EPG_SELECTION_SINGLE_BLUE = 27
	WHERE_EVENTVIEW = 28
	# HDSatelit: an extra name from enigma2 OE-Alliance (the settings menu entry from there), used by some plugins.
	# It receives a new number, its own: the plugin loads without error (without the name, it crashed
	# on import); the entry from there has no menu for us. The numbers above remain as they are (our screens use them).
	WHERE_VIXMENU = 29
	# zap(session, service, **kwargs) -> (url, error) or None, before playback. Separate
	# from WHERE_PLAYSERVICE: it also receives session.
	# Asynchronous resolver; session/service operations are sent to the main one.
	WHERE_CHANNEL_ZAP = 30
	# closeMode: what the plugin list does after the plugin starts (DO_CLOSE: it closes; DO_CLOSE_RECURSIVE:
	# the menus below it also close). It is held on descriptor; our list remains open, as until now.
	DO_NOT_CLOSE = 0
	DO_CLOSE = 1
	DO_CLOSE_RECURSIVE = 2


	def __init__(self, name = "Plugin", where = [ ], description = "", icon = None, fnc = None, wakeupfnc = None, needsRestart = None, internal = False, weight = 0, closeMode = 0, serviceFilter = None, **altele):
		if altele:
			print("[Plugin] %s: argumente necunoscute, ignorate: %s" % (name, ", ".join(sorted(altele))))
		# serviceFilter (other images): for the channel menu, on which channels the entry is shown; it is held on descriptor
		self.closeMode = closeMode
		self.serviceFilter = serviceFilter
		self.name = name
		self.internal = internal
		self.needsRestart = needsRestart
		self.path = None
		if isinstance(where, list):
			self.where = where
		else:
			self.where = [ where ]
		self.description = description

		if icon is None or isinstance(icon, str):
			self.iconstr = icon
			self.icon = None
		else:
			self.iconstr = None
			self.icon = icon

		self.weight = weight

		self.wakeupfnc = wakeupfnc

		self.fnc = fnc

	def updateIcon(self, path):
		if isinstance(self.iconstr, str):
			# HDSatelit: an absolute path (TV Garden: resolveFilename(SCOPE_PLUGINS, "Extensions/TVGarden/icons/plugin.png")) is taken as
			# is, like os.path.join; pasted to the plugin folder it was not found, and the plugin remained without an icon. A name with
			# "/" in front that actually stays in the plugin folder ("/icon.png") remains as it worked before.
			from os.path import isabs
			cale = '/'.join((path, self.iconstr))
			if isabs(self.iconstr) and not isfile(cale):
				cale = self.iconstr
			# HDSatelit: plugins written for other images also have .svg icons, which the image does not draw; the icon no longer stops the
			# plugin from loading: the .png with the same name next to it is taken, if it exists, otherwise the plugin remains with the default one
			if cale[-4:] not in ('.png', '.jpg') and cale[-1:] != '.':
				png = cale.rsplit('.', 1)[0] + '.png'
				if isfile(png):
					cale = png
				else:
					print("[Plugin] pictograma %s nu e .png sau .jpg; pluginul %s ramane cu pictograma implicita" % (cale, self.name))
					self.icon = None
					return
			self.icon = LoadPixmap(cale)

	# HDSatelit: names from other images of the same fields (their plugins read or set them): function =
	# fnc, iconString/iconData = iconstr/icon, key = plugin folder name (or name, until loading)
	function = property(lambda self: self.fnc, lambda self, f: setattr(self, "fnc", f))
	iconString = property(lambda self: self.iconstr, lambda self, v: setattr(self, "iconstr", v))
	iconData = property(lambda self: self.icon if self.iconstr is None else None)

	def _getKey(self):
		if "_hdsKey" in self.__dict__:
			return self.__dict__["_hdsKey"]
		from os.path import basename, normpath
		return basename(normpath(self.path)) if self.path else self.name

	def _setKey(self, valoare):
		self.__dict__["_hdsKey"] = valoare

	key = property(_getKey, _setKey)

	def getWakeupTime(self):
		return self.wakeupfnc and self.wakeupfnc() or -1

	def __call__(self, *args, **kwargs):
		# a plugin error does not stop the receiver: log, warning, non-modal message
		try:
			return self.fnc(*args, **kwargs)
		except Exception as exc:
			print("[Plugin] error in plugin %s (%s):" % (self.name, self.path))
			print_exc()
			self.reportError(exc)
			return None

	def _parametri(self):
		"""function parameters, without self for a bound method; None when signature cannot be read (a function from C, an annotation
		that cannot be evaluated in Python 3.14)"""
		try:
			return list(signature(self.fnc).parameters.values())
		except Exception:
			return None

	def cereListaCanale(self):
		"""The plugin cannot start without the channel list: second mandatory argument or mandatory servicelist. In the movie
		player, where the list does not exist, such a plugin does not appear."""
		parametri = self._parametri()
		if parametri is None:
			return False
		pozitionale = [p for p in parametri if p.kind in _POZITIONALE]
		if len(pozitionale) > 1 and pozitionale[1].default is Parameter.empty:
			return True
		return any(p.name == "servicelist" and p.kind == Parameter.KEYWORD_ONLY and p.default is Parameter.empty for p in parametri)

	def apelDeschidere(self, session, servicelist=None):
		"""(args, kwargs) with which the plugin opens, after its signature:
		f(session) session=; f(session, **kw) session=, servicelist=; f(session, servicelist) both by name;
		f(session, sl) with second mandatory, other name: both positional; f(sess) positional; f(sess, **kw) positional and
		servicelist=; f(*a, **kw) and f(**kw) by name; f(*a) positional; signature unread: session=. A second
		optional argument with another name is not a channel list and receives nothing. Without a channel list (None),
		servicelist is not given at all."""
		parametri = self._parametri()
		if parametri is None:
			return (), {"session": session}
		pozitionale = [p for p in parametri if p.kind in _POZITIONALE]
		pe_nume = [p.name for p in parametri if p.kind in _PE_NUME]
		oricate = any(p.kind == Parameter.VAR_POSITIONAL for p in parametri)
		cuvinte = any(p.kind == Parameter.VAR_KEYWORD for p in parametri)
		args, kw = [], {}
		if "session" in pe_nume:
			kw["session"] = session
		elif pozitionale or (oricate and not cuvinte):
			args.append(session)
		elif cuvinte:
			kw["session"] = session
		if servicelist is not None:
			if "servicelist" in pe_nume:
				kw["servicelist"] = servicelist
			elif len(pozitionale) > 1 and pozitionale[1].default is Parameter.empty:
				args, kw = [session, servicelist], {}
			elif cuvinte:
				kw["servicelist"] = servicelist
		return tuple(args), kw

	def deschide(self, session, servicelist=None):
		"""Opens the plugin from any list (blue key, Extensions, web page), with the call appropriate to its signature. A
		single attempt: the same function is not resumed after a TypeError, the first attempt may have effects. The old error
		is deleted here, and a new one is put by reportError; so after a successful opening, none remains."""
		args, kw = self.apelDeschidere(session, servicelist)
		try:
			from Components.PluginComponent import plugins
			plugins.eroriDeschidere.pop(self.path or self.name, None)
		except Exception:
			print_exc()
		# ADR0512A: addresses written incorrectly in the plugin file (EStalker's e-portals.txt...) are corrected right
		# now, if the file has changed (Components/HdsAdresa.py); for other plugins, nothing
		try:
			from Components import HdsAdresa
			HdsAdresa.laDeschidere(self.path)
		except Exception:
			print_exc()
		modul = getattr(self.fnc, '__module__', None)
		if modul is not None and modul.startswith('Plugins.Extensions.IPTVPlayer.'):
			from Components.HdsPregatireExtensii import deschide
			return deschide(self, session, servicelist, lambda: self(*args, **kw))
		return self(*args, **kw)

	def motivDeschidere(self):
		"""text for the user when the last opening failed, otherwise empty"""
		from Components.PluginComponent import plugins, motivOm
		mesaj = plugins.eroriDeschidere.get(self.path or self.name)
		return _("Nu a putut porni: %s") % motivOm(mesaj) if mesaj else ""

	def motivTaste(self):
		"""text for the user when the plugin's keymap.xml is broken (the plugin opens further), otherwise empty"""
		from Components.PluginComponent import plugins
		mesaj = plugins.eroriTaste.get(self.path)
		return _("Problemă cu tastele: %s") % mesaj if mesaj else ""

	def reportError(self, exc):
		try:
			from Components.PluginComponent import plugins
			from Tools import Notifications
			from Screens.MessageBox import MessageBox
			plugins.warnings.append((self.name, str(exc)))
			plugins.eroriDeschidere[self.path or self.name] = str(exc) or type(exc).__name__
			# HDSatelit: a Python module missing from our feed installs itself (Components/HdsModuleLipsa.py)
			try:
				from Components import HdsModuleLipsa
				HdsModuleLipsa.dinExceptie(exc, self.path, self.name)
			except Exception:
				print_exc()
			Notifications.AddPopup(_("Plugin %s stopped with an error:\n%s") % (self.name, exc), MessageBox.TYPE_ERROR, 15, "plugin_error_%s" % self.name)
		except Exception:
			print_exc()

	def __eq__(self, other):
		return isinstance(other, PluginDescriptor) and self.fnc == other.fnc

	def __hash__(self):
		return hash(self.fnc)
