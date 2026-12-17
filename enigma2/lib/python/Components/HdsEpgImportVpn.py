# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""VPN-ul ales pentru import si explicatia timeoutului, comune TV/web."""
import sys
import time

_TEXT = ''
_INTREBAT = False


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


def text():
	return _TEXT


def reseteaza():
	global _TEXT, _INTREBAT
	_TEXT, _INTREBAT = '', False


def esteTimeout(eroare):
	valoare = getattr(eroare, 'value', eroare)
	return isinstance(valoare, TimeoutError) or 'timeout' in type(valoare).__name__.lower() or \
		any(t in str(valoare).lower() for t in ('timed out', 'timeout'))


def inainteDeImport(valabil, configurat=False, vpn=None, dormi=time.sleep, acum=time.monotonic):
	"""Numai pe lucrator. Managerul VPN existent serializeaza pornirea; importul nu e oprit la esec."""
	if vpn is None:
		if not configurat and 'Components.HdsVpn' not in sys.modules:
			return ''
		from Components import HdsVpn as vpn
	if not configurat and not vpn.setari().get('pornit'):
		return ''
	if not valabil():
		return ''
	inceput = acum()
	# O alta lucrare VPN nu este intrerupta si nici dublata.
	while vpn.LUCRARI.stare().get('lucreaza'):
		if not valabil():
			return ''
		if acum() - inceput >= 90:
			return _t('VPN-ul nu este încă pregătit. Încerc importul prin legătura disponibilă.')
		dormi(.1)
	if vpn.vpnViu():
		return ''
	if not valabil():
		return ''
	vpn.pornesteVpn()
	while vpn.LUCRARI.stare().get('lucreaza'):
		if not valabil():
			return ''
		if acum() - inceput >= 90:
			return _t('VPN-ul nu este încă pregătit. Încerc importul prin legătura disponibilă.')
		dormi(.1)
	if not vpn.vpnViu():
		return _t('VPN-ul nu a pornit. Încerc importul prin legătura disponibilă.')
	return ''


def noteaza(mesaj):
	global _TEXT
	_TEXT = mesaj


def propune():
	global _TEXT, _INTREBAT
	_TEXT = _t('Sursa nu răspunde. Dacă ai nevoie de VPN pentru ea, pornește VPN-ul și încearcă din nou.')
	if _INTREBAT:
		return
	_INTREBAT = True
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		def raspuns(da):
			if da is True:
				from Components import HdsGhidInternet, HdsVpn
				HdsGhidInternet.seteazaVpnImport(True)
				HdsVpn.pornesteVpn()
		Notifications.AddNotificationWithCallback(raspuns, MessageBox,
			_t('Sursa nu răspunde. Vrei să pornesc VPN-ul și să îl folosesc înaintea importurilor următoare?'),
			type=MessageBox.TYPE_YESNO, default=False, title=_t('Ghidul TV din internet'))
	except ImportError:
		pass
