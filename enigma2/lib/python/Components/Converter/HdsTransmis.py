# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTransmis.py: "in network" sign in the info bar and second bar, while the TV channel is currently streamed
# to a browser or external player (Components/HdsTransmisie.py, Manager.transmise: exactly the recordings that
# yield on zap, so the sign and channel list cannot be separated).
#   <convert type="HdsTransmis">Active</convert> true while the TV channel is streamed (with ConditionalShowHide)
#   <convert type="HdsTransmis">Text</convert> sign text, in uppercase, while it is streamed; otherwise
# "" It is re-read at source events (session.CurrentService: zap, service start) and when a transmission
# starts or stops (Manager.urmaresteTransmise, on the main thread).

from Components.Converter.Converter import Converter
from Components.Element import cached


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _manager():
	"""Stream manager, or None: on other images (skin installed as extension) the module does not exist and the sign
	remains off."""
	try:
		from Components import HdsTransmisie
	except ImportError:
		return None
	try:
		return HdsTransmisie.manager()
	except Exception as e:
		print("[HdsTransmis] transmisiile: %r" % (e,))
		return None


class HdsTransmis(Converter):
	def __init__(self, arg):
		Converter.__init__(self, arg)
		self.fel = (arg or "").strip()
		m = _manager()
		self._m = m
		if m is not None:
			m.urmaresteTransmise(self._laSchimbare)

	def _laSchimbare(self):
		Converter.changed(self, (self.CHANGED_ALL,))

	def _refTv(self):
		"""TV channel, as text: from source (session.CurrentService) or navigation."""
		nav = getattr(self.source, "navcore", None)
		if nav is None:
			try:
				import NavigationInstance
				nav = NavigationInstance.instance
			except Exception:
				nav = None
		try:
			ref = nav.getCurrentlyPlayingServiceReference() if nav is not None else None
			return ref.toString() if ref is not None else ""
		except Exception:
			return ""

	def _transmis(self):
		m = self._m
		if m is None:
			return False
		try:
			transmise = m.transmise()
			if not transmise:
				return False
			from Components.HdsTransmisie import refCurata
			ref = refCurata(self._refTv())
			return ref is not None and ref in transmise
		except Exception as e:
			print("[HdsTransmis] %r" % (e,))
			return False

	@cached
	def getBoolean(self):
		return self._transmis()

	boolean = property(getBoolean)

	@cached
	def getText(self):
		if self.fel != "Text" or not self._transmis():
			return ""
		return _("În rețea").upper()

	text = property(getText)

	def destroy(self):
		m, self._m = self._m, None
		if m is not None:
			try:
				m.renuntaTransmise(self._laSchimbare)
			except Exception:
				pass
		Converter.destroy(self)

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['_manager'])
