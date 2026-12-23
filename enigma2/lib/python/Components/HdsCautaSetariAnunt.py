# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""A short, one-time message about "Search in menu" (Screens/HdsCautaSetari.py).

Eduard, 13.11.2026 21:36: people don't find settings (e.g., subtitles) because the menu is different from other
images; at startup, the image must tell them that settings search exists.

How it works:
- mytest.py calls start(session) immediately after "What's new" (Screens/HdsJurnalVersiuni.arata_la_pornire), so
  the message enters the notification queue after it and opens after the startup wizard, over the TV bar, not over it.
- Remembered in config.hdsatelit.cautaSetariAnuntat (Yes/No). The key does not exist before 0.7.5, so the message appears
  once at the first startup after updating to 0.7.5 and once at the first startup after a new receiver flash (new
  settings); after OK or EXIT it no longer appears. No off setting and no question: the user only presses OK.
- Queue clears only when the TV bar is active: in standby, the message waits for wake-up. Extra guard: if the receiver is
  in standby or a movie is playing underneath when shown, the message closes itself, unmarked, and returns at the next startup.
- When the receiver started by itself, from a timer (scheduled recording), the message is not queued at all: without a
  closing time, it would hold the queue and the standby request after recording would wait for an OK. Appears at the next
  human-initiated startup.
- The path in the message is written from translated names (MENU > Search in menu, first row of any menu, Screens/Menu.py),
  so it is correct in any language.
Receiver startup does not depend on the mode: any error remains only in the log."""

ID_NOTITA = 'hds_cauta_setari_anunt'
# what the message returns when it closed itself (standby or movie underneath): not marked as seen.
AMANAT = 'amanat'


import builtins


def _(text):
	"""enigma2 translation (gettext put in builtins at boot); on PC, in tests, the Romanian text."""
	tradu = getattr(builtins, '_', None)
	return tradu(text) if callable(tradu) else text


def _jurnal(text):
	print('[HdsCautaSetariAnunt] %s' % text)


def _setare():
	"""config.hdsatelit.cautaSetariAnuntat, created at the first request (as in Components/HdsJurnalVersiuni._config_jurnal).
	None outside the interface (PC, tests)."""
	try:
		from Components.config import config, ConfigSubsection, ConfigYesNo
	except Exception:
		return None
	try:
		# hasattr() is not safe on ConfigSubsection (throws KeyError, not AttributeError): search in content.items.
		if 'hdsatelit' not in config.content.items:
			config.hdsatelit = ConfigSubsection()
		if 'cautaSetariAnuntat' not in config.hdsatelit.content.items:
			config.hdsatelit.cautaSetariAnuntat = ConfigYesNo(default=False)
		return config.hdsatelit.cautaSetariAnuntat
	except Exception:
		return None


def drum():
	"""Path to search, with translated name: "MENU > Search in menu" (first row of any menu)."""
	return ' > '.join(('MENU', _('Caută în meniu')))


def texte():
	"""(title, text, row with path) of the message, in the interface language."""
	return (_('Nu găsești o setare?'),
		_('Scrie numele ei în „Caută în meniu”, de exemplu „subtitrări”, și ajungi direct la ea.'),
		_('%s (primul rând)') % drum())


def de_aratat(setare=None):
	"""True as long as the user has not yet seen the message."""
	if setare is None:
		setare = _setare()
	if setare is None:
		return False
	try:
		return not setare.value
	except Exception:
		return False


def marcheaza(rezultat=None, setare=None):
	"""Called on message close: remembers it as seen (except for self-closing, POSTPONED)."""
	if rezultat == AMANAT:
		_jurnal('amanat pana la pornirea urmatoare (standby sau film)')
		return False
	if setare is None:
		setare = _setare()
	if setare is None:
		return False
	try:
		setare.value = True
		setare.save()
		# Existing writer keeps the mark without waiting for the dialog flash.
		from Components.config import configfile
		configfile.saveInBackground()
		return True
	except Exception as e:
		_jurnal('nu s-a putut tine minte: %s' % e)
		return False


def _nepotrivit(session):
	"""True if now is not the time: receiver is in standby or a movie is playing underneath (player)."""
	try:
		from Screens import Standby
		if Standby.inStandby:
			return True
	except Exception:
		pass
	try:
		stiva = getattr(session, 'dialog_stack', None) or []
		dedesubt = stiva[-1][0] if stiva else None
		if dedesubt is not None and any(c.__name__ == 'MoviePlayer' for c in type(dedesubt).__mro__):
			return True
	except Exception:
		pass
	return False


def _ecran():
	"""Message class: standard theme window (MessageBox, info type), with standby and movie guard."""
	from Screens.MessageBox import MessageBox
	from enigma import eTimer

	class HdsCautaSetariAnunt(MessageBox):
		def __init__(self, session):
			titlu, text, rand = texte()
			MessageBox.__init__(self, session, text, type=MessageBox.TYPE_INFO, titlu=titlu, puncte=[rand])
			self._amana = _nepotrivit(session)
			self._ceas = eTimer()
			self._ceas.callback.append(self._inchideAmanat)
			self.onShown.append(self._verifica)

		def _verifica(self):
			if self._amana:
				self._ceas.start(0, True)

		def _inchideAmanat(self):
			self.close(AMANAT)

	return HdsCautaSetariAnunt


def _trezitDeCeas():
	"""True when the receiver started by itself, from a timer (reading kept by Navigation in Tools.StbHardware)."""
	try:
		from Tools.StbHardware import getFPWasTimerWakeup
		return bool(getFPWasTimerWakeup())
	except Exception:
		return False


def porneste(session):
	"""Puts the message in the notification queue, if the user hasn't seen it yet. True if it queued it. Never throws."""
	try:
		if not de_aratat():
			return False
		if _trezitDeCeas():
			_jurnal('pornit de ceas (inregistrare programata): mesajul ramane pentru pornirea urmatoare')
			return False
		from Tools.Notifications import AddNotificationWithIDCallback
		AddNotificationWithIDCallback(marcheaza, ID_NOTITA, _ecran())
		return True
	except Exception as e:
		_jurnal('aratarea la pornire: %s' % e)
		return False
