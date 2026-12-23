# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# NetworkTime.py: the name that foreign plugins (AutoBouquetsMaker, OpenTV Zapper) import to find out when the receiver
# time has changed: `from Components.NetworkTime import ntpsyncpoller` and `ntpsyncpoller.addTimeUpdatedCallback(f)`. For
# us, the time is kept by the image (Components/HdsCeas.py: transponders, NTP, HTTPS); this module synchronizes nothing,
# it only notifies plugins: for every m_timeUpdated signal from C++ (secure time, time changed) it calls their functions,
# once for every jump over 60 s, like the images for which the plugins are written.
#   ntpSyncPoller / ntpsyncpoller same object (both names are required)
#   addTimeUpdatedCallback(f), removeTimeUpdatedCallback(f), onTimeUpdated (list)
#   startTimer(), stopTimer(), timeCheck() required by some plugins; here it only checks the time jump
from time import time

PRAG_SALT = 60


class NTPSyncPoller:
	def __init__(self):
		self.onTimeUpdated = []
		self.previousTime = time()
		self._legat = False

	def _leaga(self):
		"""m_timeUpdated is linked at the first request of a plugin (enigma import may be missing, e.g., in tests)."""
		if self._legat:
			return
		try:
			from enigma import eDVBLocalTimeHandler
			eDVBLocalTimeHandler.getInstance().m_timeUpdated.get().append(self.timeCheck)
			self._legat = True
		except Exception as e:
			print("[NetworkTime] m_timeUpdated: %r" % (e,))

	def timeCheck(self):
		acum = time()
		if acum > 10000 and abs(acum - self.previousTime) > PRAG_SALT:
			for f in list(self.onTimeUpdated):
				if callable(f):
					try:
						f()
					except Exception as e:
						print("[NetworkTime] functia pluginului %r: %r" % (f, e))
		self.previousTime = acum

	def startTimer(self):
		self._leaga()

	def stopTimer(self):
		pass

	def addTimeUpdatedCallback(self, func):
		self._leaga()
		if func not in self.onTimeUpdated:
			self.onTimeUpdated.append(func)

	def removeTimeUpdatedCallback(self, func):
		if func in self.onTimeUpdated:
			self.onTimeUpdated.remove(func)


ntpSyncPoller = NTPSyncPoller()
ntpsyncpoller = ntpSyncPoller
