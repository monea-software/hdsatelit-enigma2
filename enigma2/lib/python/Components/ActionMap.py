# Modified by moneasoftware.com and hdsatelit.com, 2026
from enigma import eActionMap

# Screen arrows written for other images (FileCommander file manager, their text editors): there, the screen
# stops its own list navigation (enableAutoNavigation(False), a C++ list method) and moves the cursor itself
# from its map to the NavigationActions context. In our case, the native list binds ListboxActions with priority
# 0 when created, so before the Python maps bound at screen opening, and it would take UP/DOWN. This context is
# therefore bound last with priority -1 (before the list). None of our screens use NavigationActions.
CONTEXT_NAVIGARE = "NavigationActions"

# HDSatelit: keys that plugins from other images expect in common contexts and our keymap lacks (SetupActions
# menu/info, ColorActions redlong..bluelong, EPGSelectActions menu...) reside in keymap.xml under
# <context>.straine. This context is bound ONLY by maps created by foreign plugin code, so our screens receive
# neither new keys nor "unknown action" rows in the log (decision from 11.11.2026, variant 1).
SUFIX_STRAINE = ".straine"
_IP_AUDIO_LIVE = ("IPAudioPlusLiveActions", "IPAudioPlusLiveActions" + SUFIX_STRAINE)

# HDSatelit: short and long press for foreign plugins, as in OE-Alliance. There, a key that also has a long variant
# triggers the short one on release (flags="b") and the long one on hold (flags="l"), and the release after a long
# press triggers nothing (their C++ sends it as flag 5, "stop"). In our case, colors, INFO, HELP, and EXIT trigger
# the short one on press (flags="m" in our contexts) and our C++ sends the "stop" flag only in addition to "b" (OEA16,
# lib/actions/action.cpp: rows with "b" also trigger after long, so our maps remain unchanged): when held, the key first triggered the short,
# then the long (EPGSearch: held BLUE opened AutoTimer export, not the list). For foreign maps (only them):
# - <context>.straine has short also on "b"; when the map also has a long variant on the key (OEA17, below), the short one
#   no longer triggers on press from our context, but on release from .straine;
# - The release after a long press used by a foreign plugin no longer triggers the short one. If the plugin has no long
#   variant (e.g., it has only "cancel", not "close"), the release triggers the short one so the key does not remain without
# effect. The key and current flag are held by _pazitorTasta, bound without context and before all others (it always
# returns 0, so it stops no key); it binds to the first foreign map and never unbinds. Our maps do not pass through
# here. OEA17 (12.11.2026): the short one is postponed to release ONLY when the same plugin map also has a long variant
# on the same key (e.g., "blue" and "bluelong"); otherwise, it triggers on press so that regular keys are not delayed (RED
# of a plugin that lacks "redlong" responds as on our screens). In OE-Alliance, colors always trigger on release; in our case,
# the delay remains only where it is truly needed. The release triggers the short one from <context>.straine only in the
# map that postponed it on press (otherwise it would trigger a second time). In OE-Alliance plugin sources (1151 maps,
# parallel-1111b/OEA17), no map holds a long variant without the short one, so "same map" is sufficient.
# Actions that keymap.xml sends additionally on key hold (r) and release (b); a map that binds only the press (m) does
# not want them: they remain untreated (0), as before, but without the "unknown action" row in the log.
ACTIUNI_TINERE_ELIBERARE = {
	"DirectionActions": frozenset(("upRepeated", "downRepeated", "leftRepeated", "rightRepeated",
		"upUp", "downUp", "leftUp", "rightUp")),
}
PRIORITATE_PAZITOR = -0x7FFFFFFF - 1
STEAG_APASARE = 1  # "m" bit (1 << flagMake)
STEAG_ELIBERARE = 2  # "b" bit in keymap flags (1 << flagBreak)
STEAG_LUNG = 8  # "l" bit (1 << flagLong)
STEAG_STOP = 32  # "s" bit (1 << 5, "stop": release after long press, as in OE-Alliance)
_tasta = {"cod": -1, "steag": -1, "lunga_folosita": False, "amanate": set()}
_pazitor = []


def _pazitorTasta(key, flag):
	try:
		if flag != 4:  # 4 = character (keyboard), not a key
			if flag == 0:
				_tasta["lunga_folosita"] = False
				_tasta["amanate"] = set()
			_tasta["cod"] = key
			_tasta["steag"] = flag
	except Exception:
		pass
	return 0


def _areLunga(harta, cod):
	"""True when the (foreign) map has, on key `cod`, a long action ("l") it can trigger."""
	oprite = getattr(harta, "disbledActions", ())
	for ctx in harta.contexts:
		for c in (ctx, ctx + SUFIX_STRAINE):
			for actiune in harta.actions:
				if actiune in oprite:
					continue
				for tasta, steaguri in queryKeyBinding(c, actiune):
					if tasta == cod and steaguri & STEAG_LUNG:
						return True
	return False


def _legaPazitorul():
	if not _pazitor:
		try:
			eActionMap.getInstance().bindAction("", PRIORITATE_PAZITOR, _pazitorTasta)
			_pazitor.append(_pazitorTasta)
		except Exception as e:
			print("[ActionMap] pazitorul tastelor nu s-a legat: %s" % e)


def _pe(context, action, cod, steag):
	"""True when `action` is bound in `context` on key `cod` with flag (bit) `steag`."""
	for tasta, steaguri in queryKeyBinding(context, action):
		if tasta == cod and steaguri & steag:
			return True
	return False


def _opritaPentruStraine(harta, context, action):
	"""True when a foreign map action should not be triggered now (see above)."""
	if not _pazitor:
		return False
	steag = _tasta["steag"]
	cod = _tasta["cod"]
	if steag == 1:
		if not _tasta["lunga_folosita"]:
			if context.endswith(SUFIX_STRAINE) and _pe(context[:-len(SUFIX_STRAINE)], action, cod, STEAG_APASARE) \
					and _pe(context, action, cod, STEAG_ELIBERARE):
				# OEA17: short from .straine triggers on release only if the map postponed it on press; otherwise
				# it already triggered on press from our context (map has no long variant)
				return id(harta) not in _tasta["amanate"]
			return False
		# OEA16: rows with "s" (flag 5, "stop", e.g., volumeUpStop) are sent by C++ exactly at the release after long
		# (lib/actions/action.cpp); they trigger, as in OE-Alliance
		return not _pe(context, action, cod, STEAG_STOP)
	if steag in (0, 2) and not context.endswith(SUFIX_STRAINE):
		# Another foreign map has already postponed this press (it has a long one): this one also postpones it, so the short one
		# triggers only once, on release, from the map that postponed it first
		if _pe(context + SUFIX_STRAINE, action, cod, STEAG_ELIBERARE) and (_tasta["amanate"] or _areLunga(harta, cod)):
			if steag == 0:
				_tasta["amanate"].add(id(harta))
			return True
	return False


def _hartaStraina():
	"""True when the map is made by foreign plugin code: the first frame outside this file is under /Plugins/
	and is not an image plugin (HdsPluginuriImagine.pluginImagine). Any doubt: False (map remains ours)."""
	import sys
	try:
		cadru = sys._getframe(1)
	except ValueError:
		return False
	aici = __file__.replace("\\", "/").rsplit("/", 1)[-1].split(".")[0]
	cale = ""
	while cadru is not None:
		cale = cadru.f_code.co_filename.replace("\\", "/")
		if cale.rsplit("/", 1)[-1].split(".")[0] != aici:
			break
		cadru = cadru.f_back
	if cadru is None or "/Plugins/" not in cale:
		return False
	try:
		from Components.HdsPluginuriImagine import pluginImagine
		return not pluginImagine(cale)
	except Exception:
		return False


def _altEcranAudio():
	"""Check focus at dispatch time, including screens wrapping another IP audio map."""
	import sys
	info = getattr(sys.modules.get("Screens.InfoBar"), "InfoBar", None)
	bar = getattr(info, "instance", None)
	screen = getattr(getattr(bar, "session", None), "current_dialog", None)
	if screen is None or screen is bar:
		return False
	module = type(screen).__module__.split(".", 3)
	plugin = module[2].lower() if len(module) >= 3 and module[0] == "Plugins" else ""
	if plugin.startswith("ipaudioplus"):
		return False
	if plugin.startswith("ipaudio"):
		return True
	for component in getattr(screen, "active_components", None) or ():
		if not isinstance(component, ActionMap) or not component.bound:
			continue
		if "audio" in plugin and "pause" in component.actions:
			return True
		for name in component.contexts:
			name = name.lower()
			if name.startswith("ipaudio") and not name.startswith("ipaudioplus"):
				return True
	return False


class ActionMap:
	def __init__(self, contexts = [ ], actions = { }, prio=0, parentScreen=None, **altele):
		# HDSatelit: format from other images: contexts can be a single name (string), actions can be missing (None),
		# parentScreen (the screen, for log only) is kept as a name
		if isinstance(contexts, str):
			contexts = [contexts]
		self.actions = actions if actions is not None else {}
		self.contexts = contexts if contexts is not None else []
		self.parentScreen = parentScreen.__class__.__name__ if parentScreen else "N/A"
		self.disbledActions = []
		self.prio = prio
		self.p = eActionMap.getInstance()
		self.bound = False
		self.exec_active = False
		self.enabled = True
		self.straine = _hartaStraina()

	def setEnabled(self, enabled):
		self.enabled = enabled
		self.checkBind()

	# Names from other images: map state, an action stopped or started alone, actions added or removed after creation
	def getEnabled(self):
		return self.enabled

	def setEnabledAction(self, action, enabled):
		oprite = self.__dict__.setdefault("disbledActions", [])
		if action in self.actions:
			if enabled and action in oprite:
				oprite.remove(action)
			elif not enabled and action not in oprite:
				oprite.append(action)

	def addAction(self, action, response):
		self.actions[action] = response

	def removeAction(self, action):
		self.actions.pop(action, None)

	def doBind(self):
		if not self.bound:
			if getattr(self, "straine", False):
				_legaPazitorul()
			for ctx in self.contexts:
				self.p.bindAction(ctx, min(self.prio, 0) - 1 if ctx == CONTEXT_NAVIGARE else self.prio, self.action)
				if getattr(self, "straine", False):
					self.p.bindAction(ctx + SUFIX_STRAINE, self.prio, self.action)
			self.bound = True

	def doUnbind(self):
		if self.bound:
			for ctx in self.contexts:
				self.p.unbindAction(ctx, self.action)
				if getattr(self, "straine", False):
					# unbindAction removes a single function binding per call: two bindings, two unbindings
					self.p.unbindAction(ctx + SUFIX_STRAINE, self.action)
			self.bound = False

	def checkBind(self):
		if self.exec_active and self.enabled:
			self.doBind()
		else:
			self.doUnbind()

	def execBegin(self):
		self.exec_active = True
		self.checkBind()

	def execEnd(self):
		self.exec_active = False
		self.checkBind()

	def action(self, context, action):
		# The live map outlives the TV screen. Yield before recording any key phase.
		if context in _IP_AUDIO_LIVE and _altEcranAudio():
			return 0
		straina = getattr(self, "straine", False)
		if straina and _opritaPentruStraine(self, context, action):
			print("[ActionMap] %s/%s nepornita acum (harta straina: scurta la eliberare, nimic dupa lunga, ca in OE-Alliance)" % (context, action))
			return 0
		print(" ".join(("action -> ", context, action)))
		if action in self.actions and action not in getattr(self, "disbledActions", ()):
			if straina and _tasta["steag"] == 3:
				_tasta["lunga_folosita"] = True
			if action == "cancel" and context in ("OkCancelActions", "OkCancelActions.straine"):
				# Compiled main.Assign.exit reads selectedList even on Back before any selection.
				# Supply it only at cancellation, without changing how the dialog loads its data.
				callback = self.actions[action]
				dialog = getattr(callback, "__self__", None)
				if type(dialog).__name__ == "Assign" and getattr(callback, "__name__", None) == "exit":
					module = type(dialog).__module__
					if module == "main" or (module.startswith("Plugins.") and module.endswith(".main")):
						if not hasattr(dialog, "selectedList"):
							dialog.selectedList = []
			# Keep the actual callback in the dispatch frame, even if it changes its own binding.
			functie = self.actions[action]
			try:
				from Components.HdsApelLent import cheama
			except ImportError:
				res = functie()
			else:
				res = cheama(functie)
			if res is not None:
				return res
			return 1
		else:
			if action not in ACTIUNI_TINERE_ELIBERARE.get(context, ()):
				print("unknown action %s/%s! typo in keymap?" % (context, action))
			return 0

	def destroy(self):
		pass

class NumberActionMap(ActionMap):
	def action(self, contexts, action):
		numbers = ("0", "1", "2", "3", "4", "5", "6", "7", "8", "9")
		if (action in numbers and action in self.actions):
			functie = self.actions[action]
			argumente = (int(action),)
			# Some extensions bind each digit to a function without arguments.
			# We verify the signature before calling; a function error is not retried.
			from inspect import signature
			try:
				semnatura = signature(functie)
			except (TypeError, ValueError):
				pass
			else:
				try:
					semnatura.bind(*argumente)
				except TypeError:
					try:
						semnatura.bind()
					except TypeError:
						pass
					else:
						argumente = ()
			try:
				from Components.HdsApelLent import cheama
			except ImportError:
				res = functie(*argumente)
			else:
				res = cheama(functie, *argumente)
			if res is not None:
				return res
			return 1
		else:
			return ActionMap.action(self, contexts, action)

class HelpableActionMap(ActionMap):
	"""An Actionmap which automatically puts the actions into the helpList.

	The context can also be a list; the help goes with the first one."""
	
	# sorry for this complicated code.
	# it's not more than converting a "documented" actionmap 
	# (where the values are possibly (function, help)-tuples)
	# into a "classic" actionmap, where values are just functions.
	# the classic actionmap is then passed to the ActionMap constructor,
	# the collected helpstrings (with correct context, action) is
	# added to the screen's "helpList", which will be picked up by
	# the "HelpableScreen".
	def __init__(self, parent, context, actions = None, prio=0, description=None):
		actions = actions or { }
		contexte = list(context) if isinstance(context, (list, tuple)) else [context]
		self.description = description
		alist = [ ]
		adict = { }
		for (action, funchelp) in actions.items():
			# check if this is a tuple
			if isinstance(funchelp, tuple):
				alist.append((action, funchelp[1]))
				adict[action] = funchelp[0]
			else:
				adict[action] = funchelp

		ActionMap.__init__(self, contexte, adict, prio)

		parent.helpList.append((self, contexte[0], alist))

# Names required by plugins.
# Other images keep bound key functions here (in our case in Tools/KeyBindings): same functions, under the same name
def queryKeyBinding(context, action):
	from Tools.KeyBindings import queryKeyBinding as q
	return q(context, action)


def addKeyBinding(filename, key, context, mapTo, flags):
	from Tools.KeyBindings import addKeyBinding as a
	return a(filename, key, context, mapTo, flags)


def removeKeyBindings(filename):
	from Tools.KeyBindings import removeKeyBindings as r
	return r(filename)


def loadKeymap(filename, replace=False):
	import keymapparser
	if replace:
		keymapparser.removeKeymap(filename)
	keymapparser.readKeymap(filename)


def removeKeymap(filename):
	import keymapparser
	keymapparser.removeKeymap(filename)


class HelpableNumberActionMap(NumberActionMap, HelpableActionMap):
	def __init__(self, parent, contexts, actions=None, prio=0, description=None):
		# NumberActionMap handles keys 0-9; help texts are set by HelpableActionMap
		HelpableActionMap.__init__(self, parent, contexts, actions or {}, prio, description)
