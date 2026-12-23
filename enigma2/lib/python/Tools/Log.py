# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Plugins send messages or objects; the log goes to print, as in the image. The message can be missing (Log.i()), as in other Enigma2 images.
from Tools.LogConfig import LOG_TYPE_INFO, LOG_TYPE_WARNING, LOG_TYPE_ERROR


class Log:
	@staticmethod
	def _log(logType, msg, callframe=None):
		# The caller's frame is accepted, without being retained or investigated.
		print("[Log %s] %s" % (logType, msg))

	@staticmethod
	def i(msg=""):
		Log._log(LOG_TYPE_INFO, msg)

	@staticmethod
	def w(msg=""):
		Log._log(LOG_TYPE_WARNING, msg)

	@staticmethod
	def e(msg=""):
		Log._log(LOG_TYPE_ERROR, msg)

	@staticmethod
	def d(msg=""):
		Log._log("D", msg)
