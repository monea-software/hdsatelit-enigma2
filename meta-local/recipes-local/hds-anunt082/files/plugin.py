# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Once a day, a short notice on the receivers written with 0.8.0 whose feed cannot take them further: a newer image of their model is there, and it is installed once from a USB stick.

The order of the feed 0.8.0 leads to 0.8.1, which does not have these models, so Software update says "up to date", and the window of HdsImagineOnline does not come by itself on the
same base. But the receiver knows: its own daily check has read the signed list of images on a thread of its own and has kept the offer in memory. Only that offer is read here, so
nothing is searched, downloaded or computed on the thread of the interface, a model whose image is not out yet says nothing, and one that can go from the menu says nothing either.
The notice comes only when no key was pressed for a minute, on the bare channel: never over a recording, a menu or in standby. Back closes it, and it closes by itself after 30
seconds. The new image does not have this package, so the notice ends with it."""
import os
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MARK = Path('/etc/enigma2/hds-anunt082.zi')
# the check of the receiver comes 5 minutes after the start; then every 10 minutes, and every 15 seconds only while a notice waits for a quiet moment
START_S, SOON_S, LATER_S, QUIET_S = 360, 15, 600, 60
timer = None
notice = None
session = None


def offer():
	"""The whole image, newer than the running 0.8.0, that the receiver has already found for itself, or None"""
	from Components import HdsImagineOnline as I
	io = I.imagine_online
	o = io.oferta if io.rezultat == I.OFERTA and not io.ocupat() else None
	return o if o and o.get('fel') == 'imagine' and o.get('acum') == '0.8.0' and not o.get('treapta') else None


def recording():
	coming = session.nav.RecordTimer.getNextRecordingTime()
	return bool(session.nav.getRecordings()) or 0 < coming <= time.time() + 90


def quiet():
	"""The bare channel, nothing that works in the background, no key for a minute"""
	from Components import HdsActualizari as A
	from Screens import Standby
	from Screens.InfoBar import InfoBar
	return not Standby.inStandby and session.in_exec and session.current_dialog is InfoBar.instance and A.fara_taste_de() >= QUIET_S and not recording() and not A.opkg_ocupat()


def text(o):
	from Components.Language import language
	messages = dict(row.split(' ', 1) for row in (HERE / 'texte.txt').read_text(encoding='utf-8').splitlines() if row)
	page = 'https://stb.hdsatelit.com/receptoare/%s/' % o['imagine']['adresa'].split('/')[2]
	return messages.get(language.getLanguage().split('_')[0], messages['en']).replace('0.8.2', o['versiune']) + '\n' + page


def closed(*args):
	global notice
	notice = None


def check():
	global notice
	again = LATER_S
	try:
		if notice is not None:
			again = SOON_S
			if recording() and session.current_dialog is notice:
				notice.close()
			return
		o = offer()
		day = time.strftime('%Y-%m-%d', time.localtime())
		if o is None or MARK.exists() and MARK.read_text().strip() == day:
			return
		again = SOON_S
		if day < '2026-12-24' or not quiet():          # a clock that is not set yet says 1970 or the day of the build
			return
		from Screens.MessageBox import MessageBox
		notice = session.openWithCallback(closed, MessageBox, text(o), type=MessageBox.TYPE_INFO, timeout=30)
		new = MARK.with_suffix('.zi.tmp')
		new.write_text(day + '\n')
		os.replace(str(new), str(MARK))
	except Exception as exc:
		again = LATER_S
		print('[HdsAnunt082] %s: %s' % (type(exc).__name__, exc))
	finally:
		timer.start(again * 1000, True)


def start(reason, **kwargs):
	global session, timer
	if reason == 0 and kwargs.get('session') is not None and timer is None:
		from enigma import eTimer
		session = kwargs['session']
		timer = eTimer()
		timer.callback.append(check)
		timer.start(START_S * 1000, True)


def Plugins(**kwargs):
	from Plugins.Plugin import PluginDescriptor
	return [PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=start)]
