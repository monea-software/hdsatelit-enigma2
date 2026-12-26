# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Once a day, a short notice on the Vu+ 4K receivers that cannot go to HD Satelit 0.8.2 from the menu: it is there, and it is installed once from a USB stick.

Only for the written images and the models of modele.json. There the update is refused by the receiver itself (a driver or a library of the written image would
have to change), and the whole image is not written from the menu on Vu+ 4K (HdsPazaModel.SCRIERE_VUPLUS), so HdsImagineOnline says nothing. The other models get
its window, which installs the whole image after a Yes: they are not here. Never over a recording, a menu or in standby; Back closes it, and it closes by itself
after 30 seconds. The channel goes on. The new image does not have this package, so the notice ends with it."""
import json
import os
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MARK = Path('/etc/enigma2/hds-anunt082.zi')
FIRST_S, LATER_S = 15, 600
timer = None
notice = None
session = None
address = None


def due(day, last, idle, recording):
	"""A new day on the clock of the receiver (never before the release: a clock that is not set yet says 1970 or the day of the build)"""
	return bool(idle and not recording and day >= '2026-12-24' and last != day)


def page(image, model, eligible):
	"""The address of the model's page when this receiver needs the stick, None otherwise"""
	return eligible.get(image.get('baza'), {}).get(model) if image.get('versiune') == '0.8.0' else None


def closed(*args):
	global notice
	notice = None


def wait(seconds):
	timer.start(seconds * 1000, True)


def check():
	global notice, address
	from Screens import Standby
	from Screens.InfoBar import InfoBar
	from Screens.MessageBox import MessageBox
	from Components.Language import language
	from Components import HdsActualizari as A
	again = FIRST_S
	try:
		now = time.time()
		day = time.strftime('%Y-%m-%d', time.localtime(now))
		nav = session.nav
		coming = nav.RecordTimer.getNextRecordingTime()
		recording = bool(nav.getRecordings()) or 0 < coming <= now + 90
		if notice is not None:
			if recording and session.current_dialog is notice:
				notice.close()
			return
		last = MARK.read_text().strip() if MARK.exists() else ''
		if last == day:
			again = LATER_S
			return
		idle = not Standby.inStandby and session.current_dialog is InfoBar.instance and session.in_exec
		if not due(day, last, idle, recording) or A.opkg_ocupat():
			return
		if address is None:
			model = dict(row.split('=', 1) for row in Path('/etc/hdsatelit-model').read_text().splitlines() if '=' in row).get('machinebuild', '').strip()
			address = page(A.imaginea(), model, json.loads((HERE / 'modele.json').read_text())) or ''
		if not address:
			again = 0
			return
		messages = dict(row.split(' ', 1) for row in (HERE / 'texte.txt').read_text(encoding='utf-8').splitlines() if row)
		text = messages.get(language.getLanguage().split('_')[0], messages['en']) + '\n' + address
		notice = session.openWithCallback(closed, MessageBox, text, type=MessageBox.TYPE_INFO, timeout=30)
		new = MARK.with_suffix('.zi.tmp')
		new.write_text(day + '\n')
		os.replace(str(new), str(MARK))
	except Exception as exc:
		again = LATER_S
		print('[HdsAnunt082] %s: %s' % (type(exc).__name__, exc))
	finally:
		if again:
			wait(again)


def start(reason, **kwargs):
	global session, timer
	if reason == 0 and kwargs.get('session') is not None and timer is None:
		from enigma import eTimer
		session = kwargs['session']
		timer = eTimer()
		timer.callback.append(check)
		wait(FIRST_S)


def Plugins(**kwargs):
	from Plugins.Plugin import PluginDescriptor
	return [PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=start)]
