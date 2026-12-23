# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""VPN chosen for import and timeout explanation, common to TV/web."""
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
	"""Worker only. Existing VPN manager serializes startup; import is not stopped on failure."""
	if vpn is None:
		if not configurat and 'Components.HdsVpn' not in sys.modules:
			return ''
		from Components import HdsVpn as vpn
	if not configurat and not vpn.setari().get('pornit'):
		return ''
	if not valabil():
		return ''
	inceput = acum()
	# Another VPN job is not interrupted or duplicated.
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
	if vpn.setari().get('pornit'):
		# Asked by the user and dropped now: the try of the guard, which does not turn the VPN off when it fails.
		vpn.LUCRARI.porneste(vpn.LUCRARE_PORNESTE, vpn._repornesteDupaCadere)
	else:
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
