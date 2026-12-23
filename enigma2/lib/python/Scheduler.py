# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# The plugin registers functions by key and builds the data for a schedule.

__all__ = ("SchedulerEntry", "TIMERTYPE", "AFTEREVENT", "addFunctionTimer", "functionTimers")


class TIMERTYPE:
	# The proof requires only the OTHER identifier, without a specific numerical value.
	OTHER = "other"


class AFTEREVENT:
	# The plugin only requests keeping the option without action after scheduling.
	NONE = "none"


class SchedulerEntry:
	def __init__(self, begin, end, timerType=TIMERTYPE.OTHER, afterEvent=AFTEREVENT.NONE):
		# We keep the requested data; this module does not execute schedules.
		self.begin = int(begin)
		self.end = int(end)
		self.timerType = timerType
		self.afterEvent = afterEvent
		self.function = None
		self.repeated = 0


class _Registru(dict):
	def getItem(self, key, default=None):
		return self.get(key, default)

	def remove(self, key):
		self.pop(key, None)


functionTimers = _Registru()


def addFunctionTimer(key, name, function, cancel, useOwnThread=False):
	# We retain the functions, without starting work or a thread for recording.
	functionTimers[key] = (name, function, cancel, bool(useOwnThread))
