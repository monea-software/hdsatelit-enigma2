# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""ZeroTier (package hdsatelit-zerotier): on/off, joining one network by its 16-character ID, its state and address. TV and web use the
same worker. The daemon is asked through its local HTTP port, with the key it makes at every start in RAM."""
import builtins
import http.client
import json
import os
import re
import time

from Components import HdsReteaPrivata as P


def _(text):
	"""The language of the interface, put in builtins by Components/Language.py. gettext.gettext asks a catalogue that does not exist: nothing was translated."""
	return getattr(builtins, "_", str)(text)


PACHET = 'hdsatelit-zerotier'
INIT = '/etc/init.d/hds-zerotier'
CONF = '/etc/enigma2/hdsatelit/zerotier.conf'
RULARE = '/run/zerotier-one'
GOL = dict(instalat=False, pornit=False, stare='', adrese=[], retea='', nume='', receptor='')


def id_retea(text):
	"""The ID as the user writes it: spaces and capitals do not matter; None when it is not a network ID."""
	text = re.sub(r'\s', '', text or '').lower()
	return text if re.fullmatch('[0-9a-f]{16}', text) else None


def _citeste(nume):
	with open(os.path.join(RULARE, nume), encoding='ascii') as f:
		return f.read(256).strip()


def _cere(metoda, cale, corp=None):
	c = http.client.HTTPConnection('127.0.0.1', int(_citeste('zerotier-one.port')), timeout=10)
	try:
		c.request(metoda, '/' + cale, corp, {'X-ZT1-Auth': _citeste('authtoken.secret')})
		r = c.getresponse()
		text = r.read().decode('utf-8', 'replace')
		if r.status != 200:
			raise OSError('%s: %s %s' % (cale, r.status, text[:200]))
		return json.loads(text) if text.strip() else {}
	finally:
		c.close()


def _merge():
	return os.path.exists(os.path.join(RULARE, 'zerotier-one.port'))


def citeste():
	conf = P.citeste_conf(CONF)
	rez = dict(GOL, instalat=os.path.isfile(INIT), pornit=conf.get('enabled') == '1', retea=conf.get('network', ''))
	if not (rez['instalat'] and rez['pornit'] and _merge()):
		return rez
	stare = _cere('GET', 'status')
	rez.update(receptor=str(stare.get('address') or ''))
	for r in _cere('GET', 'network'):
		if r.get('id') == rez['retea']:
			rez.update(stare=str(r.get('status') or ''), nume=str(r.get('name') or ''),
				adrese=[a.split('/')[0] for a in r.get('assignedAddresses') or []])
	return rez


def _porneste():
	if P.comanda([INIT, 'enable'], 120):
		raise RuntimeError(_('ZeroTier nu a pornit pe acest receptor.'))


def _paraseste(veche):
	"""The network is taken out of the settings first, so also a daemon that does not answer comes back without it."""
	P.scrie_conf(CONF, network='')
	if veche and _merge():
		try:
			_cere('DELETE', 'network/' + veche)
		except (OSError, http.client.HTTPException):
			P.comanda([INIT, 'restart'], 120)


def executa(actiune, valoare=''):
	veche = P.citeste_conf(CONF).get('network', '')
	if actiune == 'instaleaza':
		P.instaleaza(PACHET)
	elif actiune == 'porneste':
		_porneste()
	elif actiune == 'opreste':
		if P.comanda([INIT, 'disable'], 30):
			raise RuntimeError(_('ZeroTier nu s-a oprit. Apasă din nou.'))
	elif actiune == 'retea':
		noua = id_retea(valoare)
		if not noua:
			raise RuntimeError(_('ID-ul rețelei are 16 caractere: cifre și litere de la a la f.'))
		if noua != veche:
			_paraseste(veche)
		P.scrie_conf(CONF, network=noua)
		# writing the ID also turns ZeroTier on: one step instead of two
		_porneste()
		_cere('POST', 'network/' + noua, '{}')
		for _i in range(20):
			rez = citeste()
			if rez['stare'] not in ('', 'REQUESTING_CONFIGURATION'):
				return rez
			time.sleep(0.25)
	elif actiune == 'paraseste':
		_paraseste(veche)
	elif actiune != 'citeste':
		raise ValueError(actiune)
	return citeste()


manager = P.Manager(executa, GOL, 'HdsZeroTier')


def text(s):
	if s.get('lucreaza'):
		return _('Un moment...')
	if s['eroare']:
		return s['eroare']
	if not s['instalat']:
		return _('Programul ZeroTier nu este instalat încă. Apasă pe Instalează.')
	if not s['pornit']:
		return _('ZeroTier este oprit.')
	if not s['retea']:
		return _('ZeroTier este pornit. Scrie ID-ul rețelei tale (16 caractere, din contul ZeroTier).')
	if s['stare'] == 'OK':
		return _('Conectat. Adresa receptorului: %s') % (', '.join(s['adrese']) or _('rețeaua nu i-a dat încă una'))
	if s['stare'] == 'ACCESS_DENIED':
		return _('Așteaptă aprobarea: în contul tău ZeroTier, la această rețea, aprobă aparatul %s.') % s['receptor']
	if s['stare'] == 'NOT_FOUND':
		return _('Rețeaua %s nu există. Verifică ID-ul.') % s['retea']
	if s['stare'] == 'REQUESTING_CONFIGURATION':
		return _('Se conectează la rețea. Dacă durează peste un minut, verifică ID-ul.')
	if s['stare'] == 'AUTHENTICATION_REQUIRED':
		return _('Rețeaua cere logare în browser. În contul ZeroTier oprește logarea (SSO) pentru acest aparat.')
	if s['stare'] == 'PORT_ERROR':
		return _('Receptorul nu a putut face placa de rețea pentru ZeroTier.')
	return _('Se conectează...')
