# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# FallbackTimer.py: timers of a backup receiver on the network, as requested by EPG plugins of other images (EPG search, graphical EPG):
# `from Tools.FallbackTimer import FallbackTimerList`. Our image has no backup receiver, so its list is always empty here and the plugin
# works only with the receiver's timers: FallbackTimerList calls the given function after the screen is set (onLayoutFinish), as when
# the backup is off. What would be done on the backup receiver (add, change, delete) has nowhere to go: it proceeds with the plugin's
# error function, without new text on the screen.
from timer import TimerEntry


class FallbackTimerList(object):
	def __init__(self, parent, fallbackFunction, fallbackFunctionNOK=None):
		self.fallbackFunction = fallbackFunction
		self.fallbackFunctionNOK = fallbackFunctionNOK or fallbackFunction
		self.parent = parent
		self.headers = {}
		self.url = None
		self.list = []
		parent.onLayoutFinish.append(self.fallbackFunction)

	def cleanServiceRef(self, service_ref):
		"""reference without the channel name at the end"""
		text = str(service_ref)
		if not text.endswith(":"):
			text = text.rsplit("::", 1)[0] + ":"
		return text

	def getFallbackTimerList(self):
		self.list = []
		self.fallback()

	def _faraRezerva(self, fallbackFunction, fallbackFunctionNOK):
		# no backup exists: goes directly to the plugin's error path, without new text on the screen
		self.fallbackFunction = fallbackFunction
		self.fallbackFunctionNOK = fallbackFunctionNOK or fallbackFunction
		print("[FallbackTimer] fara receptor de rezerva: %s" % getattr(fallbackFunction, "__name__", fallbackFunction))
		self.fallbackNOK()

	def removeTimer(self, timer, fallbackFunction, fallbackFunctionNOK=None):
		self._faraRezerva(fallbackFunction, fallbackFunctionNOK)

	def toggleTimer(self, timer, fallbackFunction, fallbackFunctionNOK=None):
		self._faraRezerva(fallbackFunction, fallbackFunctionNOK)

	def addTimer(self, timer, fallbackFunction, fallbackFunctionNOK=None):
		self._faraRezerva(fallbackFunction, fallbackFunctionNOK)

	def editTimer(self, timer, fallbackFunction, fallbackFunctionNOK=None):
		self._faraRezerva(fallbackFunction, fallbackFunctionNOK)

	def cleanupTimers(self, fallbackFunction, fallbackFunctionNOK=None):
		# cleanup on backup: nothing to do, as when the backup is off
		self.fallbackFunction = fallbackFunction
		self.fallbackFunctionNOK = fallbackFunctionNOK or fallbackFunction
		self.fallback()

	def fallback(self, message=None):
		if message:
			from Screens.MessageBox import MessageBox
			self.parent.session.openWithCallback(self.fallbackNOK, MessageBox, message, MessageBox.TYPE_ERROR)
		else:
			self.fallbackFunction()

	def fallbackNOK(self, answer=None):
		self.fallbackFunctionNOK()


class FallbackTimerDirs(FallbackTimerList):
	"""recording locations on the backup; without a backup, the function is called without them"""
	def getFallbackTimerList(self):
		self.fallbackFunction()


class FallbackTimerClass(TimerEntry):
	"""a timer on the backup; none are made here (list is empty), the class is for isinstance in plugins"""
	def __init__(self, service_ref="", name="", disabled=0, timebegin=0, timeend=0, duration=0, startprepare=0, state=0, repeated=0, justplay=0, eit=0,
			afterevent=0, dirname="", description=""):
		from ServiceReference import ServiceReference
		self.service_ref = ServiceReference(service_ref and ":".join(service_ref.split(":")[:11]) or None)
		self.name = name
		self.disabled = disabled
		self.begin = timebegin
		self.end = timeend
		self.duration = duration
		self.startprepare = startprepare
		self.state = state
		self.repeated = repeated
		self.justplay = justplay
		self.eit = eit
		self.afterEvent = afterevent
		self.dirname = dirname
		self.description = description
		self.external = True
		self.tags = []
		self.repeatedbegindate = timebegin
