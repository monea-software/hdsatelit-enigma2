# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsRaportCanal.py (screens): "Report this channel" from Beta tester menu. A single step for the user: keyboard with an
# optional row (OK with empty row sends the same), then report leaves and a short message says it entered the queue.
# Without keyboard (other skin, other environment) report leaves without row. Logic: Components/HdsRaportCanal.py.

from Screens.MessageBox import MessageBox

from Components import HdsRaportCanal as R


def deschide(session):
	"""Keyboard (user row, optional), then sending; EXIT on keyboard sends nothing."""
	def gata(text):
		if text is None:
			return
		_ok, mesaj = R.trimite(session, text)
		session.open(MessageBox, mesaj, MessageBox.TYPE_INFO, timeout=6)
	try:
		from Screens.VirtualKeyBoard import VirtualKeyBoard
	except ImportError:
		gata("")
		return
	session.openWithCallback(gata, VirtualKeyBoard,
		title=_("Ce nu merge la canalul ăsta? Poți lăsa gol și apăsa OK."), text="")
