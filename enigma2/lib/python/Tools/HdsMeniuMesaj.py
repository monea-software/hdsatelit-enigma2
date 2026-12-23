# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""MENU from a tuning error closes the message and reaches the main menu."""


def leaga(ecran):
	from Components.ActionMap import ActionMap
	ecran["hdsMeniuMesaj"] = ActionMap(["InfobarMenuActions"],
		{"mainMenu": lambda: deschide(ecran)}, -2)


def deschide(ecran):
	from Screens.InfoBar import InfoBar
	bara = InfoBar.instance
	if bara is None or bara.session is not ecran.session:
		return 0
	if getattr(ecran, "hdsMeniuCerut", False):
		return 1
	ecran.hdsMeniuCerut = True
	session = ecran.session
	callback = getattr(ecran, "callback", None)

	def inchis(*valori):
		try:
			if callback is not None:
				from Tools.HdsRezultatDialog import apeleaza
				apeleaza(callback, valori)
		finally:
			# Session closes dialog first and brings back the bar. A new
			# question opened by callback keeps its place and answers.
			if session.current_dialog is bara:
				bara.mainMenu()

	ecran.callback = inchis
	ecran.close()
	return 1
