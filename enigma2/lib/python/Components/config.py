# Modified by moneasoftware.com and hdsatelit.com, 2026
from enigma import getPrevAsciiCode
from Tools.NumericalTextInput import NumericalTextInput
from Tools.Directories import resolveFilename, SCOPE_CONFIG, fileExists
from Components.Harddisk import harddiskmanager
from copy import copy as copy_copy, deepcopy as _hdsCopie
from ast import literal_eval as _hdsLiteral
import os
import marshal
import threading
from os import path as os_path
from time import localtime, strftime
from re import compile as re_compile

# the stable names given by Components/Harddisk.py (a mount or a link to the system's mount)
MEDIA_NAME_RX = re_compile(r"^/media/(hdd|usb[0-9]*)/?$")

# ConfigElement, the base class of all ConfigElements.

# it stores:
#   value    the current value, usefully encoded.
#            usually a property which retrieves _value,
#            and maybe does some reformatting
#   _value   the value as it's going to be saved in the configfile,
#            though still in non-string form.
#            this is the object which is actually worked on.
#   default  the initial value. If _value is equal to default,
#            it will not be stored in the config file
#   saved_value is a text representation of _value, stored in the config file
#
# and has (at least) the following methods:
#   save()   stores _value into saved_value,
#            (or stores 'None' if it should not be stored)
#   load()   loads _value from saved_value, or loads
#            the default if saved_value is 'None' (default)
#            or invalid.
#
# ZAP1812A: marker of an element whose saved value was never set (its __init__ not past saved_value yet)
_FARA_SALVATA = object()


class ConfigElement(object):
	_hdsGeneratieSalvate = 0

	class _DictionarViu(dict):
		"""Structure mutations invalidate the snapshot, including native pop/update."""
		def _muta(self, metoda, *args, **kw):
			try:
				return getattr(dict, metoda)(self, *args, **kw)
			finally:
				ConfigElement._hdsGeneratieSalvate += 1
		def __setitem__(self, k, v): return self._muta('__setitem__', k, v)
		def __delitem__(self, k): return self._muta('__delitem__', k)
		def clear(self): return self._muta('clear')
		def pop(self, *a): return self._muta('pop', *a)
		def popitem(self): return self._muta('popitem')
		def setdefault(self, *a): return self._muta('setdefault', *a)
		def update(self, *a, **kw): return self._muta('update', *a, **kw)
		def __ior__(self, other): return self._muta('__ior__', other)

	def _hdsCitesteSalvata(self):
		return self.__dict__.get('saved_value')

	def _hdsPuneSalvata(self, valoare):
		vechi = self.__dict__.get('saved_value', _FARA_SALVATA)
		self.__dict__['saved_value'] = valoare
		# ZAP1812A (18.12.2026): the same saved text again (save() of an unchanged setting, a new element without a saved
		# value) leaves the settings file as it was: no new generation, so the 10 s heartbeat (salveazaSchimbarile) does not
		# walk the whole settings tree again. On the PC cost gate the new elements made by the modules started after the
		# interface (~70 a minute) caused 7 walks in the first 60 s; only a really different saved value counts.
		if valoare is None and (vechi is None or vechi is _FARA_SALVATA):
			return
		if type(valoare) is str and type(vechi) is str and vechi == valoare:
			return
		ConfigElement._hdsGeneratieSalvate += 1

	saved_value = property(_hdsCitesteSalvata, _hdsPuneSalvata)

	def __init__(self):
		self.saved_value = None
		self.save_forced = False
		self.last_value = None
		self.save_disabled = False
		self.__notifiers = None
		self.__notifiers_final = None
		self.enabled = True
		self.callNotifiersOnSaveAndCancel = False

	def getNotifiers(self):
		if self.__notifiers is None:
			self.__notifiers = [ ]
		return self.__notifiers

	def setNotifiers(self, val):
		self.__notifiers = val

	notifiers = property(getNotifiers, setNotifiers)

	def getNotifiersFinal(self):
		if self.__notifiers_final is None:
			self.__notifiers_final = [ ]
		return self.__notifiers_final

	def setNotifiersFinal(self, val):
		self.__notifiers_final = val

	notifiers_final = property(getNotifiersFinal, setNotifiersFinal)

	# you need to override this to do input validation
	def setValue(self, value):
		self._value = value
		self.changed()

	def getValue(self):
		return self._value

	value = property(getValue, setValue)

	# you need to override this if self.value is not a string
	def fromstring(self, value):
		return value

	# you can overide this for fancy default handling
	def load(self):
		sv = self.saved_value
		if sv is None:
			self.value = self.default
		else:
			# _hdsDinText: a plugin class that reads text with fromString (names from other images); otherwise fromstring.
			self.value = self._hdsDinText(sv)
		# HDSatelit (TMS1, 24.11.2026; as in base enigma2): the read value also becomes last_value. Otherwise, last_value remained
		# the factory value (from __init__) and onDeselect compared against it: a saved setting "No" with factory "Yes", set
		# back to "Yes" after reboot, did not call final notifiers ("EPG Import" "Show in extensions": row did not appear),
		# and moving the cursor over the unchanged row called them in vain ("[EPGImport] Failed to update extensions menu").
		try:
			self.last_value = copy_copy(self.value)
		except Exception:
			# a corrupted saved value (ConfigNumber with "abc"): load does not crash because of this, as before.
			pass

	def tostring(self, value):
		return str(value)

	# you need to override this if str(self.value) doesn't work
	def save(self):
		if self.save_disabled or (self.value == self.default and not self.save_forced):
			self.saved_value = None
		else:
			# _hdsInText: a plugin class that writes text with toString (names from other images); otherwise tostring.
			self.saved_value = self._hdsInText(self.value)
		if self.callNotifiersOnSaveAndCancel:
			self.changed()

	def cancel(self):
		self.load()
		if self.callNotifiersOnSaveAndCancel:
			self.changed()

	def isChanged(self):
		sv = self.saved_value
		if sv is None and self.value == self.default:
			return False
		return self._hdsInText(self.value) != sv

	def changed(self):
		if self.__notifiers:
			for x in self.notifiers:
				x(self)

	def changedFinal(self):
		if self.__notifiers_final:
			for x in self.notifiers_final:
				x(self)

	def clearNotifiers(self):
		self.notifiers = []
		self.notifiers_final = []

	def removeNotifier(self, notifier):
		"""Takes a notifier out, also one added with extra_args; one that was not added changes nothing."""
		for lista in (self.notifiers, self.notifiers_final):
			for x in [x for x in lista if x == notifier or getattr(x, "functie", None) == notifier]:
				lista.remove(x)

	def addNotifier(self, notifier, initial_call = True, immediate_feedback = True, extra_args = None):
		assert callable(notifier), "notifiers must be callable"
		if extra_args is not None:
			notifier = _NotificareCuArgumente(notifier, extra_args)
		if immediate_feedback:
			self.notifiers.append(notifier)
		else:
			self.notifiers_final.append(notifier)
		# CHECKME:
		# do we want to call the notifier
		#  - at all when adding it? (yes, though optional)
		#  - when the default is active? (yes)
		#  - when no value *yet* has been set,
		#    because no config has ever been read (currently yes)
		#    (though that's not so easy to detect.
		#     the entry could just be new.)
		if initial_call:
			notifier(self)

	def disableSave(self):
		self.save_disabled = True

	def __call__(self, selected):
		return self.getMulti(selected)

	def onSelect(self, session):
		pass

	def onDeselect(self, session):
		if not self.last_value == self.value:
			self.changedFinal()
			self.last_value = self.value

	# HDSatelit: a setting created by a plugin written for other images sometimes writes and reads its text with toString
	# / fromString, the names from there (FootOnSat 1.7, with its ConfigDictionarySet). When the first class defining one
	# of the two names only has the one from there, load(), save() and isChanged() use the plugin's pair; otherwise
	# tostring / fromstring, as before. Text that its fromString does not understand (written before with str())
	# is read as before.
	def _hdsNumeStrain(self, mic, mare):
		if mic in self.__dict__:
			return None
		for clasa in type(self).__mro__:
			if mic in clasa.__dict__:
				return None
			if mare in clasa.__dict__:
				return getattr(self, mare)
		return None

	def _hdsDinText(self, text):
		f = self._hdsNumeStrain("fromstring", "fromString")
		if f is not None:
			try:
				return f(text)
			except Exception as e:
				print("[config] %s.fromString: %r, textul citit ca pana acum" % (type(self).__name__, e))
		return self.fromstring(text)

	def _hdsInText(self, value):
		f = self._hdsNumeStrain("tostring", "toString")
		if f is not None:
			try:
				return f(value)
			except Exception as e:
				print("[config] %s.toString: %r, textul scris ca pana acum" % (type(self).__name__, e))
		return self.tostring(value)

KEY_LEFT = 0
KEY_RIGHT = 1
KEY_OK = 2
KEY_DELETE = 3
KEY_BACKSPACE = 4
KEY_HOME = 5
KEY_END = 6
KEY_TOGGLEOW = 7
KEY_ASCII = 8
KEY_TIMEOUT = 9
KEY_NUMBERS = list(range(12, 12+10))
KEY_0 = 12
KEY_9 = 12+9

class ActionKeys:
	"""Key codes requested by plugins, identical to KEY_*."""
	LEFT = KEY_LEFT
	RIGHT = KEY_RIGHT
	NUMBER_0 = KEY_0


def getKeyNumber(key):
	assert key in KEY_NUMBERS
	return key - KEY_0

class choicesList(object): # XXX: we might want a better name for this
	LIST_TYPE_LIST = 1
	LIST_TYPE_DICT = 2

	def __init__(self, choices, type = None):
		if type is None:
			if isinstance(choices, list):
				type = choicesList.LIST_TYPE_LIST
			elif isinstance(choices, dict):
				type = choicesList.LIST_TYPE_DICT
			elif hasattr(choices, "keys") and hasattr(choices, "__getitem__"):
				# RPC1312A: different type of dictionary (OrderedDict from another module, a Mapping): like a dict.
				choices = dict(choices)
				type = choicesList.LIST_TYPE_DICT
			else:
				# RPC1312A (13.12.2026, report watchdog: 37 receivers, 142 packets, "'choicesList' object has no attribute
				# 'type'"): enigma2 runs with python -O, so the assert here disappeared and a tuple, range or generator left
				# the object without .type; the first reading of the setting stopped the interface. A sequence is a list.
				try:
					choices = list(choices)
				except TypeError:
					choices = []
				type = choicesList.LIST_TYPE_LIST
		self.choices = choices
		self.type = type

	def __list__(self):
		if self.type == choicesList.LIST_TYPE_LIST:
			ret = [x[0] if isinstance(x, tuple) else x for x in self.choices]
		else:
			ret = list(self.choices.keys())
		return ret or [""]

	def __iter__(self):
		if self.type == choicesList.LIST_TYPE_LIST:
			ret = [x[0] if isinstance(x, tuple) else x for x in self.choices]
		else:
			ret = self.choices
		return iter(ret or [""])

	def __len__(self):
		return len(self.choices) or 1

	def __getitem__(self, index):
		if not self.choices:
			# Same virtual choice as for length, iteration and default.
			return [""][index]
		if self.type == choicesList.LIST_TYPE_LIST:
			ret = self.choices[index]
			if isinstance(ret, tuple):
				ret = ret[0]
			return ret
		return list(self.choices.keys())[index]

	def index(self, value):
		lista = self.__list__()
		try:
			return lista.index(value)
		except ValueError:
			# ConfigSelectionNumber provides .value as a number, while its choices are text (as plugins expect): we also search by text.
			if not isinstance(value, str):
				return [str(x) for x in lista].index(str(value))
			raise

	def __setitem__(self, index, value):
		if self.type == choicesList.LIST_TYPE_LIST:
			orig = self.choices[index]
			if isinstance(orig, tuple):
				self.choices[index] = (value, orig[1])
			else:
				self.choices[index] = value
		else:
			key = list(self.choices.keys())[index]
			orig = self.choices[key]
			del self.choices[key]
			self.choices[value] = orig

	def default(self):
		choices = self.choices
		if not choices:
			return ""
		if self.type is choicesList.LIST_TYPE_LIST:
			default = choices[0]
			if isinstance(default, tuple):
				default = default[0]
		else:
			default = list(choices.keys())[0]
		return default

class descriptionList(choicesList): # XXX: we might want a better name for this
	def __list__(self):
		if self.type == choicesList.LIST_TYPE_LIST:
			ret = [not isinstance(x, tuple) and x or x[1] for x in self.choices]
		else:
			ret = list(self.choices.values())
		return ret or [""]

	def __iter__(self):
		return iter(self.__list__())

	def __getitem__(self, index):
		if self.type == choicesList.LIST_TYPE_LIST:
			for x in self.choices:
				if isinstance(x, tuple):
					if x[0] == index:
						return str(x[1])
				elif x == index:
					return str(x)
			return str(index) # Fallback!
		else:
			return str(self.choices.get(index, ""))

	def __setitem__(self, index, value):
		if self.type == choicesList.LIST_TYPE_LIST:
			i = self.index(index)
			orig = self.choices[i]
			if isinstance(orig, tuple):
				self.choices[i] = (orig[0], value)
			else:
				self.choices[i] = value
		else:
			self.choices[index] = value

#
# ConfigSelection is a "one of.."-type.
# it has the "choices", usually a list, which contains
# (id, desc)-tuples (or just only the ids, in case the id
# will be used as description)
#
# Identifiers are saved as text; upon reading, the type is restored from choices.
#
class ConfigSelection(ConfigElement):
	def __init__(self, choices, default = None):
		ConfigElement.__init__(self)
		self.choices = choicesList(choices)

		if default is None:
			default = self.choices.default()

		self._descr = None
		self.default = self._value = self.last_value = default

	def setChoices(self, choices, default = None):
		self.choices = choicesList(choices)
		self._descr = None

		if default is not None and default not in self.choices:
			default = self.fromstring(self.tostring(default))
		if default is None or default not in self.choices:
			default = self.choices.default()
		self.default = default

		if self.value not in self.choices:
			self.value = default

	def setValue(self, value):
		if value in self.choices:
			self._value = value
		else:
			self._value = self.default
		self._descr = None
		self.changed()

	def tostring(self, val):
		return str(val)

	def fromstring(self, val):
		# Keep existing text identifiers, including for choices with mixed types.
		for choice in self.choices:
			if isinstance(choice, str) and choice == val:
				return choice
		for choice in self.choices:
			if str(choice) == val:
				return choice
		return val

	def getValue(self):
		return self._value

	def setCurrentText(self, text):
		i = self.choices.index(self.value)
		self.choices[i] = text
		self._descr = self.description[text] = text
		self._value = text

	value = property(getValue, setValue)

	def getIndex(self):
		return self.choices.index(self.value)

	index = property(getIndex)

	# GUI
	def handleKey(self, key):
		nchoices = len(self.choices)
		try:
			i = self.choices.index(self.value)
		except ValueError:
			# Saved value is no longer in the choices list (written by a plugin or an old version of it; JAKITAKI, Cobalt
			# skin, 09.11.2026): key no longer stops the screen, selects the first value in the list (END on the last).
			if nchoices and key in (KEY_LEFT, KEY_RIGHT, KEY_HOME, KEY_END):
				self.value = self.choices[nchoices - 1 if key == KEY_END else 0]
			return
		if key == KEY_LEFT:
			self.value = self.choices[(i + nchoices - 1) % nchoices]
		elif key == KEY_RIGHT:
			self.value = self.choices[(i + 1) % nchoices]
		elif key == KEY_HOME:
			self.value = self.choices[0]
		elif key == KEY_END:
			self.value = self.choices[nchoices - 1]

	def selectNext(self):
		nchoices = len(self.choices)
		try:
			i = self.choices.index(self.value)
		except ValueError:
			# value not in list (see handleKey): next is the first choice.
			i = -1
		self.value = self.choices[(i + 1) % nchoices]

	def getText(self):
		# HDSatelit 0.7.7 (DLG): translated at every call, like getMulti; _descr holds the untranslated description,
		# and from the second call the text arrived untranslated (in Romanian) in help, on the web page and on the front display.
		if self._descr is not None:
			descr = self._descr
		else:
			descr = self._descr = self.description[self.value]
		if descr:
			return _(descr)
		return descr

	def getMulti(self, selected):
		if self._descr is not None:
			descr = self._descr
		else:
			descr = self._descr = self.description[self.value]
		if descr:
			return ("text", _(descr))
		return ("text", descr)

	# HTML
	def getHTML(self, id):
		res = ""
		for v in self.choices:
			descr = self.description[v]
			if self.value == v:
				checked = 'checked="checked" '
			else:
				checked = ''
			res += '<input type="radio" name="' + id + '" ' + checked + 'value="' + v + '">' + descr + "</input></br>\n"
		return res;

	def unsafeAssign(self, value):
		# setValue does check if value is in choices. This is safe enough.
		self.value = value

	description = property(lambda self: descriptionList(self.choices.choices, self.choices.type))

# a binary decision.
#
# several customized versions exist for different
# descriptions.
#
boolean_descriptions = {False: "false", True: "true"}
class ConfigBoolean(ConfigElement):
	def __init__(self, default = False, descriptions = boolean_descriptions, graphic = True):
		ConfigElement.__init__(self)
		self.descriptions = descriptions
		self.value = self.last_value = self.default = default

	def handleKey(self, key):
		if key in (KEY_LEFT, KEY_RIGHT):
			self.value = not self.value
		elif key == KEY_HOME:
			self.value = False
		elif key == KEY_END:
			self.value = True

	def _valoareBool(self):
		# some plugins put "true"/"false" text instead of True/False (vavoo, report 415353): read as value.
		v = self.value
		if isinstance(v, str):
			return v.strip().lower() in ("true", "1", "yes", "on", "enable", "enabled")
		return bool(v)

	def getText(self):
		descr = self.descriptions[self._valoareBool()]
		if descr:
			return _(descr)
		return descr

	def getMulti(self, selected):
		descr = self.descriptions[self._valoareBool()]
		if descr:
			return ("text", _(descr))
		return ("text", descr)

	def tostring(self, value):
		if not value:
			return "false"
		else:
			return "true"

	def fromstring(self, val):
		if str(val).strip().lower() in ("true", "1", "yes"):
			return True
		else:
			return False

	def getHTML(self, id):
		if self.value:
			checked = ' checked="checked"'
		else:
			checked = ''
		return '<input type="checkbox" name="' + id + '" value="1" ' + checked + " />"

	# this is FLAWED. and must be fixed.
	def unsafeAssign(self, value):
		if value == "1":
			self.value = True
		else:
			self.value = False

	def onDeselect(self, session):
		if not self.last_value == self.value:
			self.changedFinal()
			self.last_value = self.value

yes_no_descriptions = {False: _("no"), True: _("yes")}
class ConfigYesNo(ConfigBoolean):
	def __init__(self, default = False):
		ConfigBoolean.__init__(self, default = default, descriptions = yes_no_descriptions)

on_off_descriptions = {False: _("off"), True: _("on")}
class ConfigOnOff(ConfigBoolean):
	def __init__(self, default = False):
		ConfigBoolean.__init__(self, default = default, descriptions = on_off_descriptions)

enable_disable_descriptions = {False: _("disable"), True: _("enable")}
class ConfigEnableDisable(ConfigBoolean):
	def __init__(self, default = False):
		ConfigBoolean.__init__(self, default = default, descriptions = enable_disable_descriptions)

def _dataText(format, t):
	"""strftime with day and month names in the menu language (Tools/HdsNumeData.py); on any error, strftime."""
	try:
		from Tools.HdsNumeData import dataText
		return dataText(format, t)
	except Exception:
		return strftime(format, t)

class ConfigDateTime(ConfigElement):
	def __init__(self, default, formatstring, increment = 86400):
		ConfigElement.__init__(self)
		self.increment = increment
		self.formatstring = formatstring
		self.value = self.last_value = self.default = int(default)

	def handleKey(self, key):
		if key == KEY_LEFT:
			self.value = self.value - self.increment
		elif key == KEY_RIGHT:
			self.value = self.value + self.increment
		elif key == KEY_HOME or key == KEY_END:
			self.value = self.default

	def getText(self):
		return _dataText(self.formatstring, localtime(self.value))

	def getMulti(self, selected):
		return ("text", _dataText(self.formatstring, localtime(self.value)))

	def fromstring(self, val):
		return int(val)

# *THE* mighty config element class
#
# allows you to store/edit a sequence of values.
# can be used for IP-addresses, dates, plain integers, ...
# several helper exist to ease this up a bit.
#
class ConfigSequence(ConfigElement):
	def __init__(self, seperator, limits, default, censor_char = ""):
		ConfigElement.__init__(self)
		assert isinstance(limits, list) and len(limits[0]) == 2, "limits must be [(min, max),...]-tuple-list"
		assert censor_char == "" or len(censor_char) == 1, "censor char must be a single char (or \"\")"
		#assert isinstance(default, list), "default must be a list"
		#assert isinstance(default[0], int), "list must contain numbers"
		#assert len(default) == len(limits), "length must match"

		self.marked_pos = 0
		self.seperator = seperator
		self.limits = limits
		self.censor_char = censor_char

		self.last_value = self.default = default
		self.value = copy_copy(default)
		self.endNotifier = None

	def validate(self):
		max_pos = 0
		num = 0
		for i in self._value:
			max_pos += len(str(self.limits[num][1]))

			if self._value[num] < self.limits[num][0]:
				self._value[num] = self.limits[num][0]

			if self._value[num] > self.limits[num][1]:
				self._value[num] = self.limits[num][1]

			num += 1

		if self.marked_pos >= max_pos:
			if self.endNotifier:
				for x in self.endNotifier:
					x(self)
			self.marked_pos = max_pos - 1

		if self.marked_pos < 0:
			self.marked_pos = 0

	def validatePos(self):
		if self.marked_pos < 0:
			self.marked_pos = 0

		total_len = sum([len(str(x[1])) for x in self.limits])

		if self.marked_pos >= total_len:
			self.marked_pos = total_len - 1

	def addEndNotifier(self, notifier):
		if self.endNotifier is None:
			self.endNotifier = []
		self.endNotifier.append(notifier)

	def handleKey(self, key):
		if key == KEY_LEFT:
			self.marked_pos -= 1
			self.validatePos()

		elif key == KEY_RIGHT:
			self.marked_pos += 1
			self.validatePos()

		elif key == KEY_HOME:
			self.marked_pos = 0
			self.validatePos()

		elif key == KEY_END:
			max_pos = 0
			num = 0
			for i in self._value:
				max_pos += len(str(self.limits[num][1]))
				num += 1
			self.marked_pos = max_pos - 1
			self.validatePos()

		elif key in KEY_NUMBERS or key == KEY_ASCII:
			if key == KEY_ASCII:
				code = getPrevAsciiCode()
				if code < 48 or code > 57:
					return
				number = code - 48
			else:
				number = getKeyNumber(key)

			block_len = [len(str(x[1])) for x in self.limits]
			total_len = sum(block_len)

			pos = 0
			blocknumber = 0
			block_len_total = [0, ]
			for x in block_len:
				pos += block_len[blocknumber]
				block_len_total.append(pos)
				if pos - 1 >= self.marked_pos:
					pass
				else:
					blocknumber += 1

			# length of numberblock
			number_len = len(str(self.limits[blocknumber][1]))

			# position in the block
			posinblock = self.marked_pos - block_len_total[blocknumber]

			oldvalue = self._value[blocknumber]
			olddec = oldvalue % 10 ** (number_len - posinblock) - (oldvalue % 10 ** (number_len - posinblock - 1))
			newvalue = oldvalue - olddec + (10 ** (number_len - posinblock - 1) * number)

			self._value[blocknumber] = newvalue
			self.marked_pos += 1

			self.validate()
			self.changed()

	def genText(self):
		value = ""
		mPos = self.marked_pos
		num = 0;
		for i in self._value:
			if value:	#fixme no heading separator possible
				value += self.seperator
				if mPos >= len(value) - 1:
					mPos += 1
			if self.censor_char == "":
				value += ("%0" + str(len(str(self.limits[num][1]))) + "d") % i
			else:
				value += (self.censor_char * len(str(self.limits[num][1])))
			num += 1
		return (value, mPos)

	def getText(self):
		(value, mPos) = self.genText()
		return value

	def getMulti(self, selected):
		(value, mPos) = self.genText()
			# only mark cursor when we are selected
			# (this code is heavily ink optimized!)
		if self.enabled:
			return ("mtext"[1-selected:], value, [mPos])
		else:
			return ("text", value)

	def tostring(self, val):
		return self.seperator.join([self.saveSingle(x) for x in val])

	def saveSingle(self, v):
		return str(v)

	def fromstring(self, value):
		return [int(x) for x in value.split(self.seperator)]

	def onDeselect(self, session):
		if self.last_value != self._value:
			self.changedFinal()
			self.last_value = copy_copy(self._value)

ip_limits = [(0,255),(0,255),(0,255),(0,255)]
class ConfigIP(ConfigSequence):
	def __init__(self, default, auto_jump = False):
		ConfigSequence.__init__(self, seperator = ".", limits = ip_limits, default = default)
		self.block_len = [len(str(x[1])) for x in self.limits]
		self.marked_block = 0
		self.overwrite = True
		self.auto_jump = auto_jump

	def handleKey(self, key):
		if key == KEY_LEFT:
			if self.marked_block > 0:
				self.marked_block -= 1
			self.overwrite = True

		elif key == KEY_RIGHT:
			if self.marked_block < len(self.limits)-1:
				self.marked_block += 1
			self.overwrite = True

		elif key == KEY_HOME:
			self.marked_block = 0
			self.overwrite = True

		elif key == KEY_END:
			self.marked_block = len(self.limits)-1
			self.overwrite = True

		elif key in KEY_NUMBERS or key == KEY_ASCII:
			if key == KEY_ASCII:
				code = getPrevAsciiCode()
				if code < 48 or code > 57:
					return
				number = code - 48
			else:
				number = getKeyNumber(key)
			oldvalue = self._value[self.marked_block]

			if self.overwrite:
				self._value[self.marked_block] = number
				self.overwrite = False
			else:
				oldvalue *= 10
				newvalue = oldvalue + number
				if self.auto_jump and newvalue > self.limits[self.marked_block][1] and self.marked_block < len(self.limits)-1:
					self.handleKey(KEY_RIGHT)
					self.handleKey(key)
					return
				else:
					self._value[self.marked_block] = newvalue

			if len(str(self._value[self.marked_block])) >= self.block_len[self.marked_block]:
				self.handleKey(KEY_RIGHT)

			self.validate()
			self.changed()

	def genText(self):
		value = ""
		block_strlen = []
		for i in self._value:
			block_strlen.append(len(str(i)))
			if value:
				value += self.seperator
			value += str(i)
		leftPos = sum(block_strlen[:(self.marked_block)])+self.marked_block
		rightPos = sum(block_strlen[:(self.marked_block+1)])+self.marked_block
		mBlock = list(range(leftPos, rightPos))
		return (value, mBlock)

	def getMulti(self, selected):
		(value, mBlock) = self.genText()
		if self.enabled:
			return ("mtext"[1-selected:], value, mBlock)
		else:
			return ("text", value)

	def getHTML(self, id):
		# we definitely don't want leading zeros
		return '.'.join(["%d" % d for d in self.value])

mac_limits = [(1,255),(1,255),(1,255),(1,255),(1,255),(1,255)]
class ConfigMAC(ConfigSequence):
	def __init__(self, default):
		ConfigSequence.__init__(self, seperator = ":", limits = mac_limits, default = default)

class ConfigPosition(ConfigSequence):
	def __init__(self, default, args):
		ConfigSequence.__init__(self, seperator = ",", limits = [(0,args[0]),(0,args[1]),(0,args[2]),(0,args[3])], default = default)

clock_limits = [(0,23),(0,59)]
class ConfigClock(ConfigSequence):
	def __init__(self, default):
		t = localtime(default)
		ConfigSequence.__init__(self, seperator = ":", limits = clock_limits, default = [t.tm_hour, t.tm_min])

	def increment(self):
		# Check if Minutes maxed out
		if self._value[1] == 59:
			# Increment Hour, reset Minutes
			if self._value[0] < 23:
				self._value[0] += 1
			else:
				self._value[0] = 0
			self._value[1] = 0
		else:
			# Increment Minutes
			self._value[1] += 1
		# Trigger change
		self.changed()

	def decrement(self):
		# Check if Minutes is minimum
		if self._value[1] == 0:
			# Decrement Hour, set Minutes to 59
			if self._value[0] > 0:
				self._value[0] -= 1
			else:
				self._value[0] = 23
			self._value[1] = 59
		else:
			# Decrement Minutes
			self._value[1] -= 1
		# Trigger change
		self.changed()

integer_limits = (0, 9999999999)
class ConfigInteger(ConfigSequence):
	def __init__(self, default, limits = integer_limits):
		ConfigSequence.__init__(self, seperator = ":", limits = [limits], default = default)

	# you need to override this to do input validation
	def setValue(self, value):
		self._value = [value]
		self.changed()

	def getValue(self):
		return self._value[0]

	value = property(getValue, setValue)

	def fromstring(self, value):
		return int(value)

	def tostring(self, value):
		return str(value)

class ConfigPIN(ConfigInteger):
	def __init__(self, default, len = 4, censor = ""):
		assert isinstance(default, int), "ConfigPIN default must be an integer"
		if default == -1:
			default = "aaaa"
		ConfigSequence.__init__(self, seperator = ":", limits = [(0, (10**len)-1)], censor_char = censor, default = default)
		self.len = len

	def getLength(self):
		return self.len

class ConfigFloat(ConfigSequence):
	def __init__(self, default, limits):
		ConfigSequence.__init__(self, seperator = ".", limits = limits, default = default)

	def getFloat(self):
		return float(self.value[1] / float(self.limits[1][1] + 1) + self.value[0])

	float = property(getFloat)

# an editable text...
class ConfigText(ConfigElement, NumericalTextInput):
	def __init__(self, default = "", fixed_size = True, visible_width = False):
		ConfigElement.__init__(self)
		NumericalTextInput.__init__(self, nextFunc = self.nextFunc, handleTimeout = False)

		self.marked_pos = 0
		self.allmarked = (default != "")
		self.fixed_size = fixed_size
		self.visible_width = visible_width
		self.offset = 0
		self.overwrite = fixed_size
		self.help_window = None
		self.value = self.last_value = self.default = default

	def validateMarker(self):
		textlen = len(self.text)
		if self.fixed_size:
			if self.marked_pos > textlen-1:
				self.marked_pos = textlen-1
		else:
			if self.marked_pos > textlen:
				self.marked_pos = textlen
		if self.marked_pos < 0:
			self.marked_pos = 0
		if self.visible_width:
			if self.marked_pos < self.offset:
				self.offset = self.marked_pos
			if self.marked_pos >= self.offset + self.visible_width:
				if self.marked_pos == textlen:
					self.offset = self.marked_pos - self.visible_width
				else:
					self.offset = self.marked_pos - self.visible_width + 1
			if self.offset > 0 and self.offset + self.visible_width > textlen:
				self.offset = max(0, textlen - self.visible_width)

	def insertChar(self, ch, pos, owr):
		if owr or self.overwrite:
			self.text = self.text[0:pos] + ch + self.text[pos + 1:]
		elif self.fixed_size:
			self.text = self.text[0:pos] + ch + self.text[pos:-1]
		else:
			self.text = self.text[0:pos] + ch + self.text[pos:]

	def deleteChar(self, pos):
		if not self.fixed_size:
			self.text = self.text[0:pos] + self.text[pos + 1:]
		elif self.overwrite:
			self.text = self.text[0:pos] + " " + self.text[pos + 1:]
		else:
			self.text = self.text[0:pos] + self.text[pos + 1:] + " "

	def deleteAllChars(self):
		if self.fixed_size:
			self.text = " " * len(self.text)
		else:
			self.text = ""
		self.marked_pos = 0

	def handleKey(self, key):
		# this will no change anything on the value itself
		# so we can handle it here in gui element
		if key == KEY_DELETE:
			self.timeout()
			if self.allmarked:
				self.deleteAllChars()
				self.allmarked = False
			else:
				self.deleteChar(self.marked_pos)
				if self.fixed_size and self.overwrite:
					self.marked_pos += 1
		elif key == KEY_BACKSPACE:
			self.timeout()
			if self.allmarked:
				self.deleteAllChars()
				self.allmarked = False
			elif self.marked_pos > 0:
				self.deleteChar(self.marked_pos-1)
				if not self.fixed_size and self.offset > 0:
					self.offset -= 1
				self.marked_pos -= 1
		elif key == KEY_LEFT:
			self.timeout()
			if self.allmarked:
				self.marked_pos = len(self.text)
				self.allmarked = False
			else:
				self.marked_pos -= 1
		elif key == KEY_RIGHT:
			self.timeout()
			if self.allmarked:
				self.marked_pos = 0
				self.allmarked = False
			else:
				self.marked_pos += 1
		elif key == KEY_HOME:
			self.timeout()
			self.allmarked = False
			self.marked_pos = 0
		elif key == KEY_END:
			self.timeout()
			self.allmarked = False
			self.marked_pos = len(self.text)
		elif key == KEY_TOGGLEOW:
			self.timeout()
			self.overwrite = not self.overwrite
		elif key == KEY_ASCII:
			self.timeout()
			newChar = chr(getPrevAsciiCode())
			if not self.useableChars or newChar in self.useableChars:
				if self.allmarked:
					self.deleteAllChars()
					self.allmarked = False
				self.insertChar(newChar, self.marked_pos, False)
				self.marked_pos += 1
		elif key in KEY_NUMBERS:
			owr = self.lastKey == getKeyNumber(key)
			newChar = self.getKey(getKeyNumber(key))
			if self.allmarked:
				self.deleteAllChars()
				self.allmarked = False
			self.insertChar(newChar, self.marked_pos, owr)
		elif key == KEY_TIMEOUT:
			self.timeout()
			if self.help_window:
				self.help_window.update(self)
			return

		if self.help_window:
			self.help_window.update(self)
		self.validateMarker()
		self.changed()

	def nextFunc(self):
		self.marked_pos += 1
		self.validateMarker()
		self.changed()

	def getValue(self):
		return self.text

	def setValue(self, val):
		# Python 3: value is str; bytes (e.g., from old files) are decoded from UTF-8.
		if isinstance(val, bytes):
			try:
				val = val.decode("utf-8")
			except UnicodeDecodeError:
				val = val.decode("utf-8", "ignore")
				print("Broken UTF8!")
		self.text = val

	value = property(getValue, setValue)
	_value = property(getValue, setValue)

	def getText(self):
		return self.text

	def getMulti(self, selected):
		if self.visible_width:
			if self.allmarked:
				mark = list(range(0, min(self.visible_width, len(self.text))))
			else:
				mark = [self.marked_pos-self.offset]
			return ("mtext"[1-selected:], self.text[self.offset:self.offset+self.visible_width]+" ", mark)
		else:
			if self.allmarked:
				mark = list(range(0, len(self.text)))
			else:
				mark = [self.marked_pos]
			return ("mtext"[1-selected:], self.text+" ", mark)

	def onSelect(self, session):
		self.allmarked = (self.value != "")
		if session is not None:
			from Screens.NumericalTextInputHelpDialog import NumericalTextInputHelpDialog
			self.help_window = session.instantiateDialog(NumericalTextInputHelpDialog, self)
			self.help_window.show()

	def onDeselect(self, session):
		self.marked_pos = 0
		self.offset = 0
		if self.help_window:
			session.deleteDialog(self.help_window)
			self.help_window = None
		if not self.last_value == self.value:
			self.changedFinal()
			self.last_value = self.value

	def getHTML(self, id):
		return '<input type="text" name="' + id + '" value="' + self.value + '" /><br>\n'

	def unsafeAssign(self, value):
		self.value = str(value)

class ConfigPassword(ConfigText):
	"""Password visible when writing and after saving; signature remains compatible."""
	def __init__(self, default = "", fixed_size = False, visible_width = False, censor = ""):
		ConfigText.__init__(self, default=default, fixed_size=fixed_size, visible_width=visible_width)
		self.scrisa = True

# lets the user select between [min, min+stepwidth, min+(stepwidth*2)..., maxval] with maxval <= max depending
# on the stepwidth
# min, max, stepwidth, default are int values
# wraparound: pressing RIGHT key at max value brings you to min value and vice versa if set to True
class ConfigSelectionNumber(ConfigSelection):
	def __init__(self, min, max, stepwidth, default = None, wraparound = False):
		self.wraparound = wraparound
		if default is None:
			default = min
		default = str(default)
		choices = []
		step = min
		while step <= max:
			choices.append(str(step))
			step += stepwidth
		
		ConfigSelection.__init__(self, choices, default)

	def getValue(self):
		return int(ConfigSelection.getValue(self))

	def setValue(self, val):
		ConfigSelection.setValue(self, str(val))

	# As plugins expect: .value is the integer. Without this line, the property came from ConfigSelection and
	# returned text (e.g., Vavoo did "30" * 2 = "3030" and crashed on comparison).
	value = property(getValue, setValue)

	# default and choices remain text; we compare as text, so the default value does not appear changed.
	def save(self):
		if self.save_disabled or (str(self.value) == str(self.default) and not self.save_forced):
			self.saved_value = None
		else:
			self.saved_value = self.tostring(self.value)
		if self.callNotifiersOnSaveAndCancel:
			self.changed()

	def isChanged(self):
		sv = self.saved_value
		if sv is None and str(self.value) == str(self.default):
			return False
		return self.tostring(self.value) != sv

	def handleKey(self, key):
		if not self.wraparound:
			if key == KEY_RIGHT:
				if len(self.choices) == (self.choices.index(str(self.value)) + 1):
					return
			if key == KEY_LEFT:
				if self.choices.index(str(self.value)) == 0:
					return
		ConfigSelection.handleKey(self, key)

class ConfigNumber(ConfigText):
	def __init__(self, default = 0):
		ConfigText.__init__(self, str(default), fixed_size = False)

	def getValue(self):
		return int(self.text)

	def setValue(self, val):
		self.text = str(val)

	value = property(getValue, setValue)
	_value = property(getValue, setValue)

	def isChanged(self):
		sv = self.saved_value
		strv = self.tostring(self.value)
		if sv is None and strv == self.default:
			return False
		return strv != sv

	def conform(self):
		pos = len(self.text) - self.marked_pos
		self.text = self.text.lstrip("0")
		if self.text == "":
			self.text = "0"
		if pos > len(self.text):
			self.marked_pos = 0
		else:
			self.marked_pos = len(self.text) - pos

	def handleKey(self, key):
		if key in KEY_NUMBERS or key == KEY_ASCII:
			if key == KEY_ASCII:
				ascii = getPrevAsciiCode()
				if not (48 <= ascii <= 57):
					return
			else:
				ascii = getKeyNumber(key) + 48
			newChar = chr(ascii)
			if self.allmarked:
				self.deleteAllChars()
				self.allmarked = False
			self.insertChar(newChar, self.marked_pos, False)
			self.marked_pos += 1
		else:
			ConfigText.handleKey(self, key)
		self.conform()

	def onSelect(self, session):
		self.allmarked = (self.value != "")

	def onDeselect(self, session):
		self.marked_pos = 0
		self.offset = 0
		if not self.last_value == self.value:
			self.changedFinal()
			self.last_value = self.value

class ConfigSearchText(ConfigText):
	def __init__(self, default = "", fixed_size = False, visible_width = False):
		ConfigText.__init__(self, default = default, fixed_size = fixed_size, visible_width = visible_width)
		NumericalTextInput.__init__(self, nextFunc = self.nextFunc, handleTimeout = False, search = True)

class ConfigDirectory(ConfigText):
	def __init__(self, default="", visible_width=60):
		ConfigText.__init__(self, default, fixed_size = True, visible_width = visible_width)

	def handleKey(self, key):
		pass

	def getValue(self):
		if self.text == "":
			return None
		else:
			return ConfigText.getValue(self)

	def setValue(self, val):
		if val == None:
			val = ""
		ConfigText.setValue(self, val)

	def getMulti(self, selected):
		if self.text == "":
			return ("mtext"[1-selected:], _("List of Storage Devices"), list(range(0)))
		else:
			return ConfigText.getMulti(self, selected)

	def onSelect(self, session):
		self.allmarked = (self.value != "")

# a slider.
class ConfigSlider(ConfigElement):
	def __init__(self, default = 0, increment = 1, limits = (0, 100)):
		ConfigElement.__init__(self)
		self.value = self.last_value = self.default = default
		self.min = limits[0]
		self.max = limits[1]
		self.increment = increment

	def checkValues(self):
		if self.value < self.min:
			self.value = self.min

		if self.value > self.max:
			self.value = self.max

	def handleKey(self, key):
		if key == KEY_LEFT:
			self.value -= self.increment
		elif key == KEY_RIGHT:
			self.value += self.increment
		elif key == KEY_HOME:
			self.value = self.min
		elif key == KEY_END:
			self.value = self.max
		else:
			return
		self.checkValues()

	def getText(self):
		return "%d / %d" % (self.value, self.max)

	def getMulti(self, selected):
		self.checkValues()
		return ("slider", self.value, self.max)

	def fromstring(self, value):
		return int(value)

# a satlist. in fact, it's a ConfigSelection.
class ConfigSatlist(ConfigSelection):
	def __init__(self, list, default = None):
		if default is not None:
			default = str(default)
		ConfigSelection.__init__(self, choices = [(str(orbpos), desc) for (orbpos, desc, flags) in list], default = default)

	def getOrbitalPosition(self):
		if self.value == "":
			return None
		return int(self.value)

	orbital_position = property(getOrbitalPosition)

class ConfigSet(ConfigElement):
	def __init__(self, choices, default = []):
		ConfigElement.__init__(self)
		if isinstance(choices, list):
			choices.sort()
			self.choices = choicesList(choices, choicesList.LIST_TYPE_LIST)
		else:
			assert False, "ConfigSet choices must be a list!"
		if default is None:
			default = []
		self.pos = -1
		default.sort()
		self.last_value = self.default = default
		self.value = default[:]

	def toggleChoice(self, choice):
		value = self.value
		if choice in value:
			value.remove(choice)
		else:
			value.append(choice)
			value.sort()
		self.changed()

	def handleKey(self, key):
		if key in KEY_NUMBERS + [KEY_DELETE, KEY_BACKSPACE]:
			if self.pos != -1:
				self.toggleChoice(self.choices[self.pos])
		elif key == KEY_LEFT:
			if self.pos < 0:
				self.pos = len(self.choices)-1
			else:
				self.pos -= 1
		elif key == KEY_RIGHT:
			if self.pos >= len(self.choices)-1:
				self.pos = -1
			else:
				self.pos += 1
		elif key in (KEY_HOME, KEY_END):
			self.pos = -1

	def genString(self, lst):
		res = ""
		for x in lst:
			res += self.description[x]+" "
		return res

	def getText(self):
		return self.genString(self.value)

	def getMulti(self, selected):
		if not selected or self.pos == -1:
			return ("text", self.genString(self.value))
		else:
			tmp = self.value[:]
			ch = self.choices[self.pos]
			mem = ch in self.value
			if not mem:
				tmp.append(ch)
				tmp.sort()
			ind = tmp.index(ch)
			val1 = self.genString(tmp[:ind])
			val2 = " "+self.genString(tmp[ind+1:])
			if mem:
				chstr = " "+self.description[ch]+" "
			else:
				chstr = "("+self.description[ch]+")"
			len_val1 = len(val1)
			return ("mtext", val1+chstr+val2, list(range(len_val1, len_val1 + len(chstr))))

	def onDeselect(self, session):
		self.pos = -1
		if not self.last_value == self.value:
			self.changedFinal()
			self.last_value = self.value[:]

	def tostring(self, value):
		return str(value)

	def fromstring(self, val):
		return eval(val)

	description = property(lambda self: descriptionList(self.choices.choices, choicesList.LIST_TYPE_LIST))

class ConfigLocations(ConfigElement):
	def __init__(self, default = [], visible_width = False):
		ConfigElement.__init__(self)
		self.visible_width = visible_width
		self.pos = -1
		self.default = default
		self.locations = []
		self.mountpoints = []
		self.value = default[:]

	def setValue(self, value):
		locations = self.locations
		loc = [x[0] for x in locations if x[3]]
		add = [x for x in value if not x in loc]
		diff = add + [x for x in loc if not x in value]
		locations = [x for x in locations if not x[0] in diff] + [[x, self.getMountpoint(x), True, True] for x in add]
		locations.sort(key = lambda x: x[0])
		self.locations = locations
		self.changed()

	def getValue(self):
		self.checkChangedMountpoints()
		locations = self.locations
		for x in locations:
			x[3] = x[2]
		return [x[0] for x in locations if x[3]]

	value = property(getValue, setValue)

	def tostring(self, value):
		return str(value)

	def fromstring(self, val):
		return eval(val)

	def load(self):
		sv = self.saved_value
		if sv is None:
			tmp = self.default
		else:
			tmp = self.fromstring(sv)
		locations = [[x, None, False, False] for x in tmp]
		self.refreshMountpoints()
		for x in locations:
			if fileExists(x[0]):
				x[1] = self.getMountpoint(x[0])
				x[2] = True
		self.locations = locations

	def save(self):
		locations = self.locations
		if self.save_disabled or not locations:
			self.saved_value = None
		else:
			self.saved_value = self.tostring([x[0] for x in locations])

	def isChanged(self):
		sv = self.saved_value
		locations = self.locations
		if val is None and not locations:
			return False
		return self.tostring([x[0] for x in locations]) != sv

	def addedMount(self, mp):
		for x in self.locations:
			if x[1] == mp:
				x[2] = True
			elif x[1] == None and fileExists(x[0]):
				x[1] = self.getMountpoint(x[0])
				x[2] = True

	def removedMount(self, mp):
		for x in self.locations:
			if x[1] == mp:
				x[2] = False

	def refreshMountpoints(self):
		self.mountpoints = [p.mountpoint for p in harddiskmanager.getMountedPartitions() if p.mountpoint != "/"]
		self.mountpoints.sort(key = lambda x: -len(x))
		# HDSatelit: /media/hdd, /media/usb* can be links to the system's mount in /run/media (Components/Harddisk.py)
		self.realMountpoints = dict((m, os_path.realpath(m).rstrip("/") + "/") for m in self.mountpoints if MEDIA_NAME_RX.match(m))

	def checkChangedMountpoints(self):
		oldmounts = self.mountpoints
		self.refreshMountpoints()
		newmounts = self.mountpoints
		if oldmounts == newmounts:
			return
		for x in oldmounts:
			if not x in newmounts:
				self.removedMount(x)
		for x in newmounts:
			if not x in oldmounts:
				self.addedMount(x)

	def getMountpoint(self, file):
		file = os_path.realpath(file)+"/"
		real = getattr(self, "realMountpoints", {})
		for m in self.mountpoints:
			if file.startswith(m) or file.startswith(real.get(m, m)):
				return m
		return None

	def handleKey(self, key):
		if key == KEY_LEFT:
			self.pos -= 1
			if self.pos < -1:
				self.pos = len(self.value)-1
		elif key == KEY_RIGHT:
			self.pos += 1
			if self.pos >= len(self.value):
				self.pos = -1
		elif key in (KEY_HOME, KEY_END):
			self.pos = -1

	def getText(self):
		return " ".join(self.value)

	def getMulti(self, selected):
		if not selected:
			valstr = " ".join(self.value)
			if self.visible_width and len(valstr) > self.visible_width:
				return ("text", valstr[0:self.visible_width])
			else:
				return ("text", valstr)
		else:
			i = 0
			valstr = ""
			ind1 = 0
			ind2 = 0
			for val in self.value:
				if i == self.pos:
					ind1 = len(valstr)
				valstr += str(val)+" "
				if i == self.pos:
					ind2 = len(valstr)
				i += 1
			if self.visible_width and len(valstr) > self.visible_width:
				if ind1+1 < self.visible_width//2:
					off = 0
				else:
					off = min(ind1+1-self.visible_width//2, len(valstr)-self.visible_width)
				return ("mtext", valstr[off:off+self.visible_width], list(range(ind1-off,ind2-off)))
			else:
				return ("mtext", valstr, list(range(ind1,ind2)))

	def onDeselect(self, session):
		self.pos = -1

# nothing.
class ConfigNothing(ConfigSelection):
	def __init__(self):
		ConfigSelection.__init__(self, choices = [("","")])

# until here, 'saved_value' always had to be a *string*.
# now, in ConfigSubsection, and only there, saved_value
# is a dict, essentially forming a tree.
#
# config.foo.bar=True
# config.foobar=False
#
# turns into:
# config.saved_value == {"foo": {"bar": "True"}, "foobar": "False"}
#


class _DictionarSalvat(ConfigElement._DictionarViu):
	"""Unknown keys participate in the same generation as loaded values."""
	def __init__(self, values=()):
		dict.__init__(self)
		for k, v in dict(values).items():
			dict.__setitem__(self, k, self._valoare(v))

	@staticmethod
	def _valoare(v):
		return _DictionarSalvat(v) if isinstance(v, dict) and not isinstance(v, _DictionarSalvat) else v

	def __setitem__(self, k, v):
		return super().__setitem__(k, self._valoare(v))

	def update(self, *args, **kw):
		for k, v in dict(*args, **kw).items():
			self[k] = v

	def setdefault(self, k, default=None):
		if k not in self:
			self[k] = default
		return self[k]

	def __ior__(self, other):
		self.update(other)
		return self


def _hdsAduceText(value):
	"""ZAP1812A: True when an element or container attached under a new name already holds saved text of its own."""
	try:
		if isinstance(value, ConfigElement):
			return value.saved_value is not None
		if isinstance(value, ConfigSubsection):
			return bool(value.content.items)
		return len(value) > 0
	except Exception:
		return True


class ConfigSubsectionContent(object):
	@property
	def stored_values(self):
		return self._stored_values

	@stored_values.setter
	def stored_values(self, values):
		nou = '_stored_values' not in self.__dict__
		self._stored_values = _DictionarSalvat(values)
		# ZAP1812A: the empty values of a NEW subsection (ConfigSubsection.__init__) change no text: no new generation
		if nou and not values:
			return
		ConfigElement._hdsGeneratieSalvate += 1


# we store a backup of the loaded configuration
# data in self.stored_values, to be able to deploy
# them when a new config element will be added,
# so non-default values are instantly available

# A list, for example:
# config.dipswitches = ConfigSubList()
# config.dipswitches.append(ConfigYesNo())
# config.dipswitches.append(ConfigYesNo())
# config.dipswitches.append(ConfigYesNo())
def _grupSalvat(values):
	"""The saved values of a group. A plain value in the settings file where the image or an extension has a group now counts as nothing saved: it raised while the
	settings were loaded and the interface did not start. Anything else that is not a group still raises."""
	try:
		return dict(values)
	except ValueError:
		if not isinstance(values, str):
			raise
		print("[Config] settings: a plain value where a group is expected, left out")
		return {}


def _incarca(item):
	"""load() of an item, as before. The file may hold a group where a plain setting is now. If the setting could not load it, it raised here and the interface did not
	start: it forgets the group. If the setting only took the group itself as its value, it starts with its default and the group stays in saved_value, so it is
	written back as before (ConfigNothing keeps the advanced settings of a tuner in simple mode this way)."""
	if not isinstance(item, ConfigElement) or not isinstance(item.saved_value, dict):
		item.load()
		return
	value = item.saved_value
	try:
		item.load()
	except Exception:
		print("[Config] settings: a group where a plain setting is expected, left out")
		item.saved_value = None
		item.load()
		return
	try:
		taken = item.value is value
	except Exception:
		taken = True
	if taken and hasattr(item, "default"):
		item.saved_value = None
		item.load()
		item.saved_value = value


class ConfigSubList(list, object):
	def _muta(self, metoda, *args, **kw):
		try:
			return getattr(list, metoda)(self, *args, **kw)
		finally:
			ConfigElement._hdsGeneratieSalvate += 1
	def __setitem__(self, k, v): return self._muta('__setitem__', k, v)
	def __delitem__(self, k): return self._muta('__delitem__', k)
	def clear(self): return self._muta('clear')
	def pop(self, *a): return self._muta('pop', *a)
	def insert(self, *a): return self._muta('insert', *a)
	def extend(self, *a): return self._muta('extend', *a)
	def remove(self, *a): return self._muta('remove', *a)
	def reverse(self): return self._muta('reverse')
	def sort(self, *a, **kw): return self._muta('sort', *a, **kw)
	def __iadd__(self, other): return self._muta('__iadd__', other)
	def __imul__(self, other): return self._muta('__imul__', other)

	def __init__(self):
		list.__init__(self)
		self.stored_values = {}

	def save(self):
		for x in self:
			x.save()

	def load(self):
		for x in self:
			_incarca(x)

	def cancel(self):
		for x in self:
			x.cancel()

	def getSavedValue(self):
		res = _DictionarSalvat()
		for i, val in enumerate(self):
			sv = val.saved_value
			if sv is not None:
				dict.__setitem__(res, str(i), sv)
		return res

	def setSavedValue(self, values):
		ConfigElement._hdsGeneratieSalvate += 1
		self.stored_values = _grupSalvat(values)
		for (key, val) in list(self.stored_values.items()):
			try:
				i = int(key)
			except ValueError:
				if not isinstance(key, str):
					raise
				continue
			if i < len(self) and (i >= -len(self) or not isinstance(key, str)):
				self[i].saved_value = val

	saved_value = property(getSavedValue, setSavedValue)

	def append(self, item):
		ConfigElement._hdsGeneratieSalvate += 1
		i = str(len(self))
		list.append(self, item)
		if i in self.stored_values:
			item.saved_value = self.stored_values[i]
			_incarca(item)

	def dict(self):
		return dict([(str(index), value) for index, value in enumerate(self)])

# same as ConfigSubList, just as a dictionary.
# care must be taken that the 'key' has a proper
# str() method, because it will be used in the config
# file.
class ConfigSubDict(ConfigElement._DictionarViu):
	def __init__(self):
		dict.__init__(self)
		self.stored_values = {}

	def save(self):
		for x in list(self.values()):
			x.save()

	def load(self):
		for x in list(self.values()):
			_incarca(x)

	def cancel(self):
		for x in list(self.values()):
			x.cancel()

	def getSavedValue(self):
		res = _DictionarSalvat()
		for (key, val) in list(self.items()):
			sv = val.saved_value
			if sv is not None:
				dict.__setitem__(res, str(key), sv)
		return res

	def setSavedValue(self, values):
		ConfigElement._hdsGeneratieSalvate += 1
		self.stored_values = _grupSalvat(values)
		for (key, val) in list(self.items()):
			if str(key) in self.stored_values:
				val.saved_value = self.stored_values[str(key)]

	saved_value = property(getSavedValue, setSavedValue)

	def __setitem__(self, key, item):
		ConfigElement._hdsGeneratieSalvate += 1
		dict.__setitem__(self, key, item)
		if str(key) in self.stored_values:
			item.saved_value = self.stored_values[str(key)]
			_incarca(item)

	def dict(self):
		return self

# Like the classes above, just with a more "native"
# syntax.
#
# some evil stuff must be done to allow instant
# loading of added elements. this is why this class
# is so complex.
#
# we need the 'content' because we overwrite
# __setattr__.
# If you don't understand this, try adding
# __setattr__ to a usual exisiting class and you will.
class SetareLipsa(AttributeError, KeyError):
	"""A setting that does not exist. The plugins ask hasattr(config.plugins, "x") or catch AttributeError; the code that catches KeyError keeps working."""
	def __str__(self):
		return AttributeError.__str__(self)


class ConfigSubsection(object):
	def __init__(self):
		self.__dict__["content"] = ConfigSubsectionContent()
		self.content.items = ConfigElement._DictionarViu()
		self.content.stored_values = { }

	def __setattr__(self, name, value):
		if name == "saved_value":
			return self.setSavedValue(value)
		assert isinstance(value, (ConfigSubsection, ConfigElement, ConfigSubList, ConfigSubDict)), "ConfigSubsections can only store ConfigSubsections, ConfigSubLists, ConfigSubDicts or ConfigElements"
		content = self.content
		if name in content.items:
			# an element replaced: its saved value may differ from the old one
			ConfigElement._hdsGeneratieSalvate += 1
			content.items[name] = value
		else:
			# ZAP1812A: a NEW name without saved text of its own (a new element, an empty subsection or list; its value from
			# the file is already in stored_values, which the snapshot keeps, and is given to it just below): the settings text
			# is the same, no new generation. An element saved before it was attached, or a filled container: new generation.
			dict.__setitem__(content.items, name, value)
			if _hdsAduceText(value):
				ConfigElement._hdsGeneratieSalvate += 1
		x = content.stored_values.get(name, None)
		if x is not None:
			#print "ok, now we have a new item,", name, "and have the following value for it:", x
			value.saved_value = x
			_incarca(value)

	def __getattr__(self, name):
		try:
			return self.content.items[name]
		except KeyError:
			raise SetareLipsa(name) from None

	def getSavedValue(self):
		res = self.content.stored_values
		for (key, val) in list(self.content.items.items()):
			sv = val.saved_value
			if sv is not None:
				dict.__setitem__(res, key, _DictionarSalvat._valoare(sv))
			elif key in res:
				dict.__delitem__(res, key)
		return res

	def setSavedValue(self, values):
		values = _grupSalvat(values)
		ConfigElement._hdsGeneratieSalvate += 1
		self.content.stored_values = values
		for (key, val) in list(self.content.items.items()):
			value = values.get(key, None)
			if value is not None:
				val.saved_value = value

	saved_value = property(getSavedValue, setSavedValue)

	def save(self):
		for x in list(self.content.items.values()):
			x.save()

	def load(self):
		for x in list(self.content.items.values()):
			_incarca(x)

	# EXIT in a settings screen that holds entire subsections (SubsSupport 2.0.0: keyCancel does x.cancel() on
	# config.plugins.subsSupport.external, report 493925): like save(), on every setting inside.
	def cancel(self):
		for x in list(self.content.items.values()):
			x.cancel()

	def dict(self):
		return self.content.items

# the root config object, which also can "pickle" (=serialize)
# down the whole config tree.
#
# we try to keep non-existing config entries, to apply them whenever
# a new config entry is added to a subsection
# also, non-existing config entries will be saved, so they won't be
# lost when a config entry disappears.
class Config(ConfigSubsection):
	def __init__(self):
		ConfigSubsection.__init__(self)

	def pickle_this(self, prefix, topickle, result):
		# The saved_value snapshot is already complete; here we do not modify dictionaries.
		# We keep the common prefix separate, without a new name or row per setting.
		prefix = prefix + '.'
		for key, val in topickle.items():
			if isinstance(val, dict):
				self.pickle_this(prefix + key, val, result)
			else:
				if isinstance(val, tuple):
					val = val[0]
				result.extend((prefix, key, '=', val, '\n'))

	def pickle(self):
		result = []
		self.pickle_this("config", self.saved_value, result)
		return ''.join(result)

	def textInEtape(self):
		"""Only saved values, including unknown keys, without recursive snapshot. Each
		yield is a checkpoint even for a branch without values. Consumed
		exclusively on the interface; the worker receives only strings.
		"""
		def salvate(obiect):
			if isinstance(obiect, ConfigSubsection):
				res = obiect.content.stored_values
				for key, val in obiect.content.items.items():
					yield ''
					sv = yield from salvate(val)
					if sv is None:
						dict.pop(res, key, None)
					else:
						dict.__setitem__(res, key, sv)
				return res
			if isinstance(obiect, (ConfigSubList, ConfigSubDict)):
				res = _DictionarSalvat()
				perechi = enumerate(obiect) if isinstance(obiect, ConfigSubList) else obiect.items()
				for key, val in perechi:
					yield ''
					sv = yield from salvate(val)
					if sv is not None:
						dict.__setitem__(res, str(key), sv)
				return res
			return obiect.saved_value
		def ramura(prefix, dictionar):
			for key, val in dictionar.items():
				yield ''
				nume = prefix + '.' + key
				if isinstance(val, dict):
					yield from ramura(nume, val)
				else:
					if isinstance(val, tuple):
						val = val[0]
					yield nume + '=' + val + '\n'
		fotografie = yield from salvate(self)
		yield from ramura('config', fotografie)

	def fotografieInEtape(self):
		"""Values saved cooperatively, then primitive tokens, without GUI
		formatting. Updating stored_values keeps the plugin download contract.
		"""
		def salvate(obiect):
			if isinstance(obiect, ConfigSubsection):
				res = obiect.content.stored_values
				for key, val in obiect.content.items.items():
					yield ''
					sv = yield from salvate(val)
					if sv is None:
						dict.pop(res, key, None)
					else:
						dict.__setitem__(res, key, sv)
				return res
			if isinstance(obiect, (ConfigSubList, ConfigSubDict)):
				res = _DictionarSalvat()
				perechi = enumerate(obiect) if isinstance(obiect, ConfigSubList) else obiect.items()
				for key, val in perechi:
					yield ''
					sv = yield from salvate(val)
					if sv is not None:
						dict.__setitem__(res, str(key), sv)
				return res
			return obiect.saved_value
		def ramura(dictionar):
			for key, value in dictionar.items():
				yield None
				if not isinstance(key, str):
					raise TypeError('Invalid settings key')
				if isinstance(value, dict):
					yield ('jos', key)
					yield from ramura(value)
					yield ('sus',)
				else:
					if isinstance(value, tuple):
						value = value[0]
					if not isinstance(value, str):
						raise TypeError('Invalid saved settings value')
					yield ('v', key, value)
		fotografie = yield from salvate(self)
		yield from ramura(fotografie)

	def unpickle(self, lines, base_file=True):
		tree = { }
		for l in lines:
			if not l or l[0] == '#':
				continue

			n = l.find('=')
			name = l[:n]
			val = l[n+1:].strip()

			names = name.split('.', 250)
#			if val.find(' ') != -1:
#				val = val[:val.find(' ')]

			base = tree

			# A settings file may hold both a value and a group under the same name (config.a=1, config.a.b=2), or a line without a key. It raised here, while the
			# settings were loaded, and the interface fell at every start (reports 5149 and 5159, 31.12.2026). The last line wins, as it always did for a value
			# after its group; a line without a key or without "=" is left out. Past 250 names the rest is one key:
			# written back the same, without the depth that raised.
			if len(names) < 2 or "=" not in l:
				continue
			for n in names[:-1]:
				child = base.get(n)
				if not isinstance(child, dict):
					child = base[n] = {}
				base = child
			base[names[-1]] = val

			if not base_file: # not the initial config file..
				#update config.x.y.value when exist
				try:
					configEntry = eval(name)
					if configEntry is not None and not isinstance(configEntry, (ConfigSubsection, ConfigSubList, ConfigSubDict)):
						configEntry.value = val
				except (SyntaxError, KeyError, AttributeError):
					pass

		# we inherit from ConfigSubsection, so ...
		#object.__setattr__(self, "saved_value", tree["config"])
		if "config" in tree:
			self.setSavedValue(tree["config"])

	def saveToFile(self, filename):
		"""The settings as text (pickle) written to `filename`; returns the text written, or None if the file could
		not be written (the file on disk then stays as it was)."""
		text = self.pickle()
		if _scrieSigur(filename, _octetiSetari(text)):
			return text
		print("Config: Couldn't write %s" % filename)
		return None

	def loadFromFile(self, filename, base_file=False):
		# bytes that are not UTF-8 (a path saved as above) come back as surrogates; strict UTF-8 raised
		# UnicodeDecodeError here, at import time, and enigma2 did not start
		f = open(filename, "r", encoding="utf-8", errors="surrogateescape")
		self.unpickle(f.readlines(), base_file)
		f.close()

def _octetiSetari(text):
	"""The settings text as the bytes of the file. A folder chosen on a stick whose file names are not UTF-8 (movie,
	timeshift or media player folder) comes with surrogates: they go back to the original bytes ("surrogateescape",
	read back the same way by loadFromFile); any other lone surrogate becomes '?'. (Encoded before any file is opened:
	once, open("w") emptied settings, then write() raised UnicodeEncodeError and every setting was lost.)"""
	try:
		return text.encode("utf-8", "surrogateescape")
	except UnicodeEncodeError:
		return text.encode("utf-8", "replace")


# HDSatelit: the last channel, kept on disk by Components/HdsCanalTinut.py (ConfigFile.salveazaSchimbarile)
CHEI_CANAL = ("config.tv.lastservice", "config.tv.lastroot", "config.radio.lastservice", "config.radio.lastroot")


def _canalDinBaza(text, baza):
	"""`text` (settings as pickle() gives them) with the lines of CHEI_CANAL as they are in `baza` (the text on disk):
	the same line, or none when `baza` has none; the lines of `baza` missing from `text` go at the end."""
	def randuri(t):
		parti = t.split("\n")
		if parti and parti[-1] == "":
			parti.pop()
		return [p + "\n" for p in parti]
	din_baza = {}
	for rand in randuri(baza):
		cheie = rand.split("=", 1)[0]
		if cheie in CHEI_CANAL and cheie not in din_baza:
			din_baza[cheie] = rand
	rez = []
	puse = set()
	for rand in randuri(text):
		cheie = rand.split("=", 1)[0]
		if cheie in CHEI_CANAL:
			if cheie in din_baza and cheie not in puse:
				rez.append(din_baza[cheie])
				puse.add(cheie)
			continue
		rez.append(rand)
	for cheie in CHEI_CANAL:
		if cheie in din_baza and cheie not in puse:
			rez.append(din_baza[cheie])
	return "".join(rez)


# The coordinator holds its mutex only for RAM, never across IO or callbacks.
# A profile reserves it on main before starting IO; ordinary saves then queue
# a fresh saved-state snapshot. Checked byte writers still report a refusal.
_stareScrieri = threading.Lock()
_discScrieri = threading.Lock()
_firScrieri = threading.local()
_tranzactieSetari = None
_scrieriActive = 0
_scrieriFundal = 0


def _amanaScriereSetari(filename, canal=False):
	with _stareScrieri:
		t = _tranzactieSetari
		if t is not None and getattr(_firScrieri, "tranzactie", None) is not t:
			t.cereri[filename] = t.cereri.get(filename, True) and canal
			return True
	return False


class TranzactieSetari:
	"""A short-lived IO reservation; only bytes and paths are used on workers."""
	def __init__(self):
		global _tranzactieSetari
		self.cereri = {}
		with _stareScrieri:
			if _tranzactieSetari is not None or _scrieriActive > globals().get("_scrieriFundal", 0):
				raise RuntimeError("Settings writer busy")
			_tranzactieSetari = self

	def ruleaza(self, functie, *args):
		precedent = getattr(_firScrieri, "tranzactie", None)
		if precedent is self:
			return functie(*args)
		# Reservation can follow a menu save. Only the worker waits for the disk;
		# profile or HDD swap is not refused for a write already started by the interface.
		# Any disk snapshot and its return must be done within this call.
		with _discScrieri:
			_firScrieri.tranzactie = self
			try:
				return functie(*args)
			finally:
				_firScrieri.tranzactie = precedent

	def preia(self):
		# Called only on main, after profile commit or memory rollback.
		with _stareScrieri:
			cereri, self.cereri = self.cereri, {}
		if not cereri:
			return []
		data = _octetiSetari(config.pickle())
		return [(filename, data, canal) for filename, canal in cereri.items()]

	def inchide(self, fortat=False):
		global _tranzactieSetari
		with _stareScrieri:
			if self.cereri and not fortat:
				return False
			if _tranzactieSetari is self:
				_tranzactieSetari = None
			return True

	def termina(self, cereri):
		return self.ruleaza(self._termina, cereri)

	def _termina(self, cereri):
		eroare = None
		for filename, data, canal in cereri:
			try:
				if canal:
					try:
						with open(filename, "rb") as f:
							baza = f.read().decode("utf-8", "surrogateescape")
					except FileNotFoundError:
						baza = ""
					data = _octetiSetari(_canalDinBaza(data.decode("utf-8", "surrogateescape"), baza))
				if not _scrieSigur(filename, data):
					raise OSError("Queued settings write failed")
				with open(filename, "rb") as f:
					if f.read() != data:
						raise OSError("Queued settings write could not be verified")
			except Exception as e:
				eroare = e
		if eroare is not None:
			raise eroare


def _scrieSigur(filename, data):
	global _scrieriActive
	with _stareScrieri:
		t = _tranzactieSetari
		if t is not None:
			if getattr(_firScrieri, "tranzactie", None) is not t:
				# No bytes are queued on refusal: a checked caller may roll back.
				return False
			proprie = True
		else:
			proprie = False
			_scrieriActive += 1
	try:
		if proprie:
			return _scrieSigurDirect(filename, data)
		with _discScrieri:
			return _scrieSigurDirect(filename, data)
	finally:
		if not proprie:
			with _stareScrieri:
				_scrieriActive -= 1


def _scrieSigurDirect(filename, data):
	"""HDSatelit: settings written safely: a new file next to the real one (the target of a symbolic link, so the link
	stays), flushed to the flash, with the rights of the old file, then put in its place with os.replace; then the
	folder is flushed too, so the new name survives a power cut. A failed write (disk full, read-only, power cut)
	leaves the old settings whole. Before, the file was emptied first and then written: a power cut in between, or a
	write error, left settings empty and every setting was lost. -> True if written. Does not raise."""
	tinta = os_path.realpath(filename)
	nou = tinta + ".nou"
	try:
		try:
			vechi = os.stat(tinta)
		except OSError:
			vechi = None
		# FLH2112A: the same settings (interface exit, a plugin that saves again) are not written on flash once more
		if vechi is not None and vechi.st_size == len(data):
			with open(tinta, "rb") as f:
				if f.read() == data:
					return True
		with open(nou, "wb") as f:
			f.write(data)
			f.flush()
			os.fsync(f.fileno())
		if vechi is not None:
			os.chmod(nou, vechi.st_mode & 0o7777)
			if hasattr(os, "chown"):
				try:
					os.chown(nou, vechi.st_uid, vechi.st_gid)
				except OSError:
					pass
		os.replace(nou, tinta)
	except (IOError, OSError, ValueError):
		try:
			os.remove(nou)
		except OSError:
			pass
		return False
	if os.name == "posix":
		try:
			fd = os.open(os_path.dirname(tinta) or ".", os.O_RDONLY)
			try:
				os.fsync(fd)
			finally:
				os.close(fd)
		except OSError:
			pass
	return True


config = Config()
config.misc = ConfigSubsection()

class _FotografiaConfig:
	def __init__(self, loturi, generatie):
		self.loturi = loturi
		self.generatie = generatie
		self.anulata = threading.Event()
		self.terminata = threading.Event()
		self.bine = False
		self.verify_only = False

	def valida(self):
		return not self.anulata.is_set() and self.generatie == ConfigElement._hdsGeneratieSalvate


# ZAP1812A (18.12.2026): while the settings are written off the interface (HdsConfigProces), the interface looks whether
# the write ended every ASTEPTARE_SCRIERE_MS (was 10 ms: ~100 ticks a second on the interface thread for as long as the
# write lasts; short on the PC, long on a receiver whose flash is slow or busy). The write itself does not wait for this
# tick; only the next save starts at most this much later.
ASTEPTARE_SCRIERE_MS = 100


class ConfigFile:
	CONFIG_FILE = resolveFilename(SCOPE_CONFIG, "settings")
	# HDSatelit: the text last written to (or found in) CONFIG_FILE, so the settings saved since then can be written by
	# salveazaSchimbarile() without writing the same file again and again; None = not known yet (after the start).
	_scris = None
	_eroareScriere = False
	# OPT1: file sign (_semnFisier) right after our last write of _scris; None = unknown.
	_semnScris = None

	@staticmethod
	def _semnFisier(cale):
		"""OPT1: (device, inode, size, change time in ns) of the file (following the link), or None."""
		try:
			st = os.stat(cale)
			return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)
		except (OSError, ValueError, TypeError):
			return None

	def load(self):
		self._heartbeat = None
		self._hashScris = None
		try:
			config.loadFromFile(self.CONFIG_FILE, True)
		except IOError as e:
			print("unable to load config (%s), assuming defaults..." % str(e))

	def save(self):
#		config.save()
		self._anuleazaFotografie()
		retry = getattr(self, '_ceasScriereFundal', None)
		if retry is not None:
			retry.stop()
		# Explicitly requested save (including on exit) waits for the already started write.
		fundal = getattr(self, "_salvareFundal", None)
		if fundal is not None:
			fundal["terminat"].wait()
		if _amanaScriereSetari(self.CONFIG_FILE):
			self._scris = None
			self._semnScris = None
			return
		# Process confirms bytes and sign, without resending large text to GUI.
		if getattr(self, '_hashScris', None) is not None and self._semnScris is not None and self._semnScris == self._semnFisier(self.CONFIG_FILE):
			from hashlib import sha256
			text = config.pickle()
			if sha256(_octetiSetari(text)).digest() == self._hashScris:
				self._scris = text
				self._eroareScriere = False
				return
		# OPT1 (0.8.0, Eduard 28.11.2026 08:58): exiting any menu (Menu.menuClosedWithConfigFlush) wrote and synced the
		# file to flash (two fsyncs) even when nothing had changed; in receiver logs, the interface thread stayed there for
		# up to 37 s. When the text is exactly what we last wrote and the file is untouched since then (same sign: inode,
		# size, change time), this text is already on disk: no more writing. Any other situation writes, as before.
		if self._semnScris is not None and self._scris is not None and self._semnScris == self._semnFisier(self.CONFIG_FILE) \
				and config.pickle() == self._scris:
			return
		self._semnScris = self._hashScris = None
		text = config.saveToFile(self.CONFIG_FILE)
		if text is not None and getattr(self, '_hdsProcesFolosit', False):
			try:
				with open(self.CONFIG_FILE, 'rb') as f:
					if f.read() != _octetiSetari(text):
						text = None
			except OSError:
				text = None
		self._eroareScriere = text is None
		if text is not None:
			self._scris = text
			self._hashScris = None
			self._semnScris = self._semnFisier(self.CONFIG_FILE)

	def saveInBackground(self, pastreazaCanal=False):
		"""Menu save: snapshot of values in slices on the interface. Simultaneous
		writes are merged into one; save() remains the synchronous barrier on exit. Write
		reservation prevents a profile transaction from overriding it."""
		if _amanaScriereSetari(self.CONFIG_FILE, canal=pastreazaCanal):
			self._scris = self._semnScris = None
			return False
		# Compatibility for consumers without GUI loop or native configuration.
		if hasattr(config, 'textInEtape') and threading.current_thread() is threading.main_thread():
			try:
				from enigma import eTimer
				ceas = getattr(self, '_ceasFotografie', None)
				if ceas is None:
					ceas = self._ceasFotografie = eTimer()
					ceas.callback.append(self._ticFotografie)
			except (ImportError, AttributeError):
				pass
			else:
				veche = getattr(self, '_fotografie', None)
				canal = pastreazaCanal and (veche['canal'] if veche is not None else True)
				if veche is not None and veche['generatie'] == ConfigElement._hdsGeneratieSalvate and ('job' not in veche or canal == veche['canal']):
					veche['canal'] = canal
					return True
				self._anuleazaFotografie()
				self._fotografie = {'iter': config.fotografieInEtape(), 'bucati': [], 'loturi': [], 'canal': canal,
					'generatie': ConfigElement._hdsGeneratieSalvate}
				ceas.start(1, True)
				return True
		text = config.pickle()
		return self._pornesteScriereFundal(text, pastreazaCanal)

	def _anuleazaFotografie(self):
		stare, self._fotografie = getattr(self, '_fotografie', None), None
		if stare is not None:
			self._ceasFotografie.stop()
			stare['iter'].close()
			if 'job' in stare:
				stare['job'].anulata.set()

	def _ticFotografie(self):
		stare = getattr(self, '_fotografie', None)
		if stare is None:
			return
		if 'job' in stare:
			job = stare['job']
			if not job.terminata.is_set():
				self._ceasFotografie.start(ASTEPTARE_SCRIERE_MS, True)
				return
			if not job.valida() or (job.verify_only and not job.bine):
				self._fotografie = None
				self.saveInBackground(pastreazaCanal=stare['canal'])
			elif not job.bine:
				self._fotografie = None
				self._reincearcaFundal(stare['canal'])
			else:
				self._fotografie = None
			return
		if stare['generatie'] != ConfigElement._hdsGeneratieSalvate:
			self.saveInBackground(pastreazaCanal=stare['canal'])
			return
		# A heartbeat with no saved mutations needs only an off-thread disk check.
		if stare['canal'] and getattr(self, '_heartbeat', None) == stare['generatie'] and self._semnScris is not None and getattr(self, '_hashScris', None):
			stare['iter'].close()
			job = stare['job'] = _FotografiaConfig([], stare['generatie'])
			job.verify_only = True
			if not self._pornesteScriereFundal(job, True):
				self._heartbeat = None
				job.terminata.set()
			self._ceasFotografie.start(ASTEPTARE_SCRIERE_MS, True)
			return
		from time import monotonic
		from Tools.HdsRaspunsTaste import cedeaza_interfata, limita_s
		if cedeaza_interfata(self._ceasFotografie, fundal=True):
			return
		pana = monotonic() + limita_s()
		try:
			for _i in range(128):
				bucata = next(stare['iter'])
				if bucata:
					stare['bucati'].append(bucata)
				if monotonic() >= pana:
					break
		except StopIteration:
			if stare['generatie'] != ConfigElement._hdsGeneratieSalvate:
				self.saveInBackground(pastreazaCanal=stare['canal'])
				return
			if _amanaScriereSetari(self.CONFIG_FILE, canal=stare['canal']):
				self._fotografie = None
				self._scris = self._semnScris = None
				return
			if stare['bucati']:
				stare['loturi'].append(marshal.dumps(tuple(stare['bucati']), 4))
				stare['bucati'] = []
			job = stare['job'] = _FotografiaConfig(stare['loturi'], stare['generatie'])
			if not self._pornesteScriereFundal(job, stare['canal']):
				job.terminata.set()
			self._ceasFotografie.start(ASTEPTARE_SCRIERE_MS, True)
			return
		except RuntimeError:
			# Structure changed between ticks: we do not write an incomplete snapshot.
			self._anuleazaFotografie()
			self.saveInBackground(pastreazaCanal=stare['canal'])
			return
		except Exception:
			self._anuleazaFotografie()
			self._eroareScriere = True
			self._reincearcaFundal(stare['canal'])
			return
		if stare['bucati']:
			stare['loturi'].append(marshal.dumps(tuple(stare['bucati']), 4))
			stare['bucati'] = []
		self._ceasFotografie.start(1, True)

	def _pornesteScriereFundal(self, text, pastreazaCanal):
		global _scrieriActive, _scrieriFundal
		with _stareScrieri:
			fundal = getattr(self, "_salvareFundal", None)
			if fundal is not None:
				fundal["cerere"] = (text, pastreazaCanal)
				return True
			if _tranzactieSetari is not None:
				_tranzactieSetari.cereri[self.CONFIG_FILE] = _tranzactieSetari.cereri.get(self.CONFIG_FILE, True) and pastreazaCanal
				return False
			if not _discScrieri.acquire(False):
				self._reincearcaFundal(pastreazaCanal)
				return False
			fundal = {"cerere": (text, pastreazaCanal), "terminat": threading.Event()}
			self._salvareFundal = fundal
			_scrieriActive += 1
			_scrieriFundal += 1
		try:
			import _thread
			_thread.start_new_thread(self._scrieFundal, (fundal,))
		except Exception:
			with _stareScrieri:
				self._salvareFundal = None
				_scrieriActive -= 1
				_scrieriFundal -= 1
				_discScrieri.release()
				fundal["terminat"].set()
			self._eroareScriere = True
			self._reincearcaFundal(pastreazaCanal)
			return False
		return True

	def _reincearcaFundal(self, canal=False):
		try:
			self._retryCanal = getattr(self, "_retryCanal", True) and canal
			ceas = getattr(self, "_ceasScriereFundal", None)
			if ceas is None:
				from enigma import eTimer
				ceas = self._ceasScriereFundal = eTimer()
				ceas.callback.append(self._reiaScriereFundal)
			if not ceas.isActive():
				ceas.start(250, True)
		except Exception:
			self._eroareScriere = True

	def _reiaScriereFundal(self):
		canal, self._retryCanal = getattr(self, "_retryCanal", False), True
		self.saveInBackground(pastreazaCanal=canal)

	def _unchangedSettings(self, job):
		# Restores may preserve inode, size and mtime. Check content as well.
		from hashlib import sha256
		if not job.valida() or self._semnScris is None or self._semnFisier(self.CONFIG_FILE) != self._semnScris:
			return False
		try:
			with open(self.CONFIG_FILE, 'rb') as f:
				digest = sha256(f.read(self._semnScris[2] + 1)).digest()
		except OSError:
			return False
		return digest == self._hashScris and self._semnFisier(self.CONFIG_FILE) == self._semnScris

	def _scrieFundal(self, fundal):
		global _scrieriActive, _scrieriFundal
		try:
			while True:
				with _stareScrieri:
					cerere, fundal["cerere"] = fundal["cerere"], None
				if cerere is not None:
					text, canal = cerere
					if isinstance(text, globals().get('_FotografiaConfig', ())):
						try:
							self._heartbeat = None
							if text.verify_only:
								text.bine = self._unchangedSettings(text)
							else:
								self._hdsProcesFolosit = True
								from Tools.HdsConfigProces import proces
								rezultat = proces().scrie(self.CONFIG_FILE, text.loturi, canal, text.valida)
								self._timpiProces = rezultat
								text.bine = rezultat is not None
								self._eroareScriere = not text.bine
								self._scris = self._verificatFundal = None
								self._semnScris = rezultat['semn'] if rezultat else None
								self._hashScris = rezultat['sha256'] if rezultat else None
							if canal and text.bine:
								self._heartbeat = text.generatie
						finally:
							# Releasing the snapshot is also bounded, outside the GUI.
							from time import sleep
							while text.loturi:
								text.loturi.pop()
								sleep(0)
							text.terminata.set()
					else:
						# Yielding is done before any CPU work, not under the state lock.
						try:
							from Tools.HdsFereastraZap import cedeaza
						except ImportError:
							pass
						else:
							cedeaza()
						if isinstance(text, list):
							text = ''.join(text)
						egalCitit = False
						if canal:
							try:
								inainte = self._semnFisier(self.CONFIG_FILE)
								with open(self.CONFIG_FILE, "rb") as f:
									baza = f.read().decode("utf-8", "surrogateescape")
							except FileNotFoundError:
								baza = ""
							text = _canalDinBaza(text, baza)
						semn = self._semnFisier(self.CONFIG_FILE)
						if canal:
							egalCitit = (semn is not None and semn == inainte and text == baza)
						bine = egalCitit or (text == self._scris and semn is not None and semn == self._semnScris)
						if not bine:
							bine = _scrieSigurDirect(self.CONFIG_FILE, _octetiSetari(text))
						self._eroareScriere = not bine
						if bine:
							self._scris = text
							self._hashScris = None
							self._semnScris = self._semnFisier(self.CONFIG_FILE)
							self._verificatFundal = text
						else:
							self._verificatFundal = None
							print("Config: Couldn't write settings in background; retry on next save")
				with _stareScrieri:
					if fundal["cerere"] is None:
						self._salvareFundal = None
						_scrieriActive -= 1
						_scrieriFundal -= 1
						_discScrieri.release()
						fundal["terminat"].set()
						return
		except Exception:
			self._eroareScriere = True
			self._verificatFundal = None
			with _stareScrieri:
				self._salvareFundal = None
				_scrieriActive -= 1
				_scrieriFundal -= 1
				_discScrieri.release()
				fundal["terminat"].set()
			print("Config: Background settings write failed; retry on next save")

	def salveazaSchimbarile(self):
		"""HDSatelit: the settings saved since the last write (element.save(): a menu confirmed with OK or Green, the
		volume...) go to CONFIG_FILE now, if there are any; nothing is written when nothing changed. Called by the
		heartbeat of Components/HdsPaznic.py every 10 s, on the main loop. Why: CONFIG_FILE is written by the clean end
		of enigma2 (mytest.py), and an interface that stopped answering is stopped by hds-watchdog with SIGTERM (then
		SIGKILL), without that end: what was saved in memory only was lost. Only saved values go to the file (the same
		text as configfile.save()); a value changed in a screen and not confirmed yet does not. The last channel
		(CHEI_CANAL) stays as it is on disk: Components/HdsCanalTinut.py keeps it in a file of its own, only after
		60 s on screen, so a channel on which the interface stopped answering within a minute is not the channel of
		the next start; the whole writes (configfile.save()) write it as before. The first time, the text on disk is
		read, so a start alone does not write the file. -> True if written now."""
		# The real configuration now also has the snapshot in slices. True value means
		# request accepted; write confirmation remains _verificatFundal/save().
		if hasattr(config, 'textInEtape') and threading.current_thread() is threading.main_thread():
			return self.saveInBackground(pastreazaCanal=True)
		# During a profile transaction even the initial read must stay off main.
		if _amanaScriereSetari(self.CONFIG_FILE, canal=True):
			self._scris = None
			return False
		if self._scris is None:
			try:
				with open(self.CONFIG_FILE, "rb") as f:
					self._scris = f.read().decode("utf-8", "surrogateescape")
			except (IOError, OSError):
				pass
		text = _canalDinBaza(config.pickle(), self._scris or "")
		if text == self._scris:
			return False
		if not _scrieSigur(self.CONFIG_FILE, _octetiSetari(text)):
			if not self._eroareScriere:
				print("Config: Couldn't write %s (the settings saved since the last write wait for the next try)"
					% self.CONFIG_FILE)
			self._eroareScriere = True
			return False
		self._scris = text
		self._hashScris = None
		self._semnScris = self._semnFisier(self.CONFIG_FILE)
		self._eroareScriere = False
		return True

	def __resolveValue(self, pickles, cmap):
		key = pickles[0]
		if key in cmap:
			if len(pickles) > 1:
				return self.__resolveValue(pickles[1:], cmap[key].dict())
			else:
				return str(cmap[key].value)
		return None

	def getResolvedKey(self, key):
		if key == "config.usage.timeshift_path":
			# Services that start directly in pause also require the path via this call.
			try:
				from Components.HdsStocare import locPornireTimeshift
				return locPornireTimeshift(config.usage)
			except (ImportError, AttributeError, KeyError, OSError):
				pass
		names = key.split('.')
		if len(names) > 1:
			if names[0] == "config":
				ret=self.__resolveValue(names[1:], config.content.items)
				if ret and len(ret):
					return ret
		print("getResolvedKey", key, "failed !! (Typo??)")
		return ""

def NoSave(element):
	element.disableSave()
	return element

configfile = ConfigFile()

configfile.load()

def getConfigListEntry(*args):
	# a single element is a title row, which cannot be selected (ConfigList skips it, elistboxcontent.cpp draws it).
	assert len(args) > 0, "getConfigListEntry needs at least a description"
	return args

def updateConfigElement(element, newelement):
	newelement.value = element.value
	return newelement

#def _(x):
#	return x
#
#config.bla = ConfigSubsection()
#config.bla.test = ConfigYesNo()
#config.nim = ConfigSubList()
#config.nim.append(ConfigSubsection())
#config.nim[0].bla = ConfigYesNo()
#config.nim.append(ConfigSubsection())
#config.nim[1].bla = ConfigYesNo()
#config.nim[1].blub = ConfigYesNo()
#config.arg = ConfigSubDict()
#config.arg["Hello"] = ConfigYesNo()
#
#config.arg["Hello"].handleKey(KEY_RIGHT)
#config.arg["Hello"].handleKey(KEY_RIGHT)
#
##config.saved_value
#
##configfile.save()
#config.save()
#print config.pickle()

class _NotificareCuArgumente:
	"""addNotifier(f, extra_args=[a, b]): f(element, [a, b]); f(element, a, b) when the plugin requires it cannot be known, so like in other images: the whole list."""
	def __init__(self, functie, extra_args):
		self.functie = functie
		self.extra_args = extra_args

	def __call__(self, element):
		return self.functie(element, self.extra_args)


# callbacks when saving a settings screen: the key is the screen name.
setupOnSave = {}


def setOnSaveCallback(setup, callback):
	setupOnSave[setup] = callback


# HDSatelit: compatibility layer with the settings API from other images (plugins written for it).
# Only what is missing is added (a class that already has the method keeps its own); nothing that works today
# changes. Key codes are the same as KEY_* above; PAGEUP...ERASE are new codes, which our settings ignore.
ActionKeys.SELECT = KEY_OK
ActionKeys.DELETE = KEY_DELETE
ActionKeys.BACKSPACE = KEY_BACKSPACE
ActionKeys.FIRST = KEY_HOME
ActionKeys.LAST = KEY_END
ActionKeys.TOGGLE = KEY_TOGGLEOW
ActionKeys.ASCII = KEY_ASCII
ActionKeys.TIMEOUT = KEY_TIMEOUT
for _i in range(10):
	setattr(ActionKeys, "NUMBER_%d" % _i, KEY_0 + _i)
ActionKeys.NUMBERS = tuple(KEY_NUMBERS)
ActionKeys.PAGEUP = 22
ActionKeys.PAGEDOWN = 23
ActionKeys.PREV = 24
ActionKeys.NEXT = 25
ActionKeys.ERASE = 26
ACTIONKEY_LEFT, ACTIONKEY_RIGHT, ACTIONKEY_SELECT = KEY_LEFT, KEY_RIGHT, KEY_OK
ACTIONKEY_DELETE, ACTIONKEY_BACKSPACE, ACTIONKEY_FIRST, ACTIONKEY_LAST = KEY_DELETE, KEY_BACKSPACE, KEY_HOME, KEY_END
ACTIONKEY_TOGGLE, ACTIONKEY_ASCII, ACTIONKEY_TIMEOUT = KEY_TOGGLEOW, KEY_ASCII, KEY_TIMEOUT
ACTIONKEY_NUMBERS = list(KEY_NUMBERS)
(ACTIONKEY_0, ACTIONKEY_1, ACTIONKEY_2, ACTIONKEY_3, ACTIONKEY_4, ACTIONKEY_5, ACTIONKEY_6, ACTIONKEY_7, ACTIONKEY_8,
	ACTIONKEY_9) = KEY_NUMBERS
ACTIONKEY_PAGEUP, ACTIONKEY_PAGEDOWN, ACTIONKEY_PREV, ACTIONKEY_NEXT, ACTIONKEY_ERASE = 22, 23, 24, 25, 26
del _i


def _hdsAdauga(clasa, nume, functie):
	if not hasattr(clasa, nume):
		setattr(clasa, nume, functie)


def _hdsTextAfisat(self, value):
	"""toDisplayString: text shown for a value (choice description, when the setting has descriptions)."""
	for camp in ("description", "descriptions"):
		try:
			d = getattr(self, camp)
			if d is not None:
				return str(d[value])
		except Exception:
			pass
	return str(value)


_hdsAdauga(ConfigElement, "toString", lambda self, value: self.tostring(value))
_hdsAdauga(ConfigElement, "fromString", lambda self, value: self.fromstring(value))
_hdsAdauga(ConfigElement, "toDisplayString", _hdsTextAfisat)
_hdsAdauga(ConfigElement, "getText", lambda self: self.toDisplayString(self.value))
_hdsAdauga(ConfigElement, "getMulti", lambda self, selected: ("text", self.getText()))
_hdsAdauga(ConfigElement, "handleKey", lambda self, key, callback=None: None)
_hdsAdauga(ConfigElement, "showHelp", lambda self, session: self.onSelect(session))
_hdsAdauga(ConfigElement, "hideHelp", lambda self, session: self.onDeselect(session))
_hdsAdauga(ConfigElement, "isReadOnly", lambda self: self.__dict__.get("_hdsDoarCitire", False))
_hdsAdauga(ConfigElement, "setReadOnly", lambda self, value: self.__dict__.__setitem__("_hdsDoarCitire", bool(value)))
_hdsAdauga(ConfigElement, "getSavedValue", lambda self: self.saved_value)
_hdsAdauga(ConfigElement, "setSavedValue", lambda self, value: setattr(self, "saved_value", value))
_hdsAdauga(ConfigElement, "getSaveDisabled", lambda self: self.save_disabled)
_hdsAdauga(ConfigElement, "setSaveDisabled", lambda self, value: setattr(self, "save_disabled", bool(value)))
_hdsAdauga(ConfigElement, "getSaveForced", lambda self: self.save_forced)
_hdsAdauga(ConfigElement, "setSaveForced", lambda self, value: setattr(self, "save_forced", bool(value)))
_hdsAdauga(ConfigSelection, "getChoices", lambda self: [x[0] if isinstance(x, (tuple, list)) else x for x in self.choices.choices] if isinstance(self.choices.choices, list) else list(self.choices.choices.keys()))
_hdsAdauga(ConfigSelection, "getDescriptions", lambda self: [self.toDisplayString(x) for x in self.getChoices()])
_hdsAdauga(ConfigSelection, "getSelectionList", lambda self: [(x, self.toDisplayString(x)) for x in self.getChoices()])
_hdsAdauga(ConfigSelection, "setSelectionList", lambda self, choices, default=None: self.setChoices(choices, default))
_hdsAdauga(ConfigSequence, "getLimits", lambda self: self.limits[0] if len(self.limits) == 1 else self.limits)
# function called after a change (handleKey(key, callback)); all settings have them, and plugin settings classes
# read it before setting it (FootOnSat 1.7: self.value = ... in __init__, then self.callback = None).
_hdsAdauga(ConfigElement, "callback", None)
descriptionsList = descriptionList


class ConfigDictionarySet(ConfigElement):
	"""Setting from other images (all four have it) that holds a dictionary of dictionaries, saved as text:
	order and choices that a plugin keeps on entries (FootOnSat, menu order). value = the dictionary;
	getConfigValue / changeConfigValue / removeConfigValue work on an entry; callback (given via handleKey) is called
	after every change, as in theirs. Saved text is read only as a value (literal_eval), not as code."""

	def __init__(self, default=None):
		ConfigElement.__init__(self)
		if default is None:
			default = {}
		self.default = default
		self.callback = None
		self.dirs = {}
		self.value = _hdsCopie(default)

	def _schimbat(self):
		self.changed()
		if callable(self.callback):
			self.callback()

	def load(self):
		sv = self.saved_value
		self.dirs = _hdsCopie(self.default) if sv is None else self.fromstring(sv)

	def save(self):
		goale = [cheie for cheie, valoare in self.dirs.items() if isinstance(valoare, (dict, list, tuple, str)) and not valoare]
		for cheie in goale:
			del self.dirs[cheie]
		if goale:
			self._schimbat()
		self.saved_value = None if self.save_disabled else self.tostring(self.dirs)
		if self.callNotifiersOnSaveAndCancel:
			self.changed()

	def handleKey(self, key, callback=None):
		self.callback = callback

	def tostring(self, value):
		return str(value)

	def fromstring(self, val):
		try:
			valoare = _hdsLiteral(val)
			if isinstance(valoare, dict):
				return valoare
		except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
			pass
		print("[config] ConfigDictionarySet: textul salvat nu e un dictionar, raman valorile din fabrica")
		return _hdsCopie(self.default)

	def getValue(self):
		return self.dirs

	def setValue(self, value):
		if isinstance(value, dict):
			inainte = self.dirs
			self.dirs = value
			if value != inainte:
				self._schimbat()

	value = property(getValue, setValue)

	def getConfigValue(self, value, config_key):
		if isinstance(value, str) and isinstance(config_key, str) and value in self.dirs and config_key in self.dirs[value]:
			return self.dirs[value][config_key]
		return None

	def changeConfigValue(self, value, config_key, config_value):
		if isinstance(value, str) and isinstance(config_key, str):
			if value in self.dirs:
				self.dirs[value][config_key] = config_value
			else:
				self.dirs[value] = {config_key: config_value}
			self._schimbat()

	def removeConfigValue(self, value, config_key):
		if isinstance(value, str) and isinstance(config_key, str) and value in self.dirs and config_key in self.dirs[value]:
			del self.dirs[value][config_key]
			self._schimbat()


def ReadOnly(element):
	"""Other images: setting is shown, but cannot be changed from lists (ConfigList bypasses it)."""
	element.setReadOnly(True)
	return element


def _hdsCuCallback(clasa):
	"""handleKey(key, callback=None) on our class with handleKey(self, key): plugins from other images also provide the
	function to call after the key (YouTube, SubsSupport); without it, everything as before."""
	f = clasa.__dict__.get("handleKey")
	if f is None or getattr(f, "_hdsCuCallback", False):
		return
	try:
		from inspect import signature
		if len(signature(f).parameters) != 2:
			return
	except (TypeError, ValueError):
		return

	def handleKey(self, key, callback=None):
		rezultat = f(self, key)
		if callback is not None:
			callback()
		return rezultat
	handleKey._hdsCuCallback = True
	handleKey.__doc__ = f.__doc__
	clasa.handleKey = handleKey


for _clasa in list(globals().values()):
	if isinstance(_clasa, type) and issubclass(_clasa, ConfigElement):
		_hdsCuCallback(_clasa)
del _clasa
