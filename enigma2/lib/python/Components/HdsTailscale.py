# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Tailscale (package hdsatelit-tailscale): on/off, linking the account with a QR code, the local network Yes/No. TV and web use the
same worker. The daemon is asked directly through its socket, so opening the screen starts no program."""
import builtins
import http.client
import ipaddress
import json
import os
import socket
import struct
import time

from Components import HdsReteaPrivata as P


def _(text):
	"""The language of the interface, put in builtins by Components/Language.py. gettext.gettext asks a catalogue that does not exist: nothing was translated."""
	return getattr(builtins, "_", str)(text)


PACHET = 'hdsatelit-tailscale'
INIT = '/etc/init.d/hds-tailscale'
CONF = '/etc/enigma2/hdsatelit/tailscale.conf'
SOCKET = '/run/tailscale/tailscaled.sock'
SYS_NET = '/sys/class/net'
# interfaces that are not the home network
STRAINE = ('lo', 'tailscale', 'zt', 'hdsvpn', 'ipsec', 'tun', 'tap', 'wg', 'ppp', 'sit', 'ip6', 'dummy', 'docker')
GOL = dict(instalat=False, pornit=False, stare='', adrese=[], legatura='', retea='')


class _Legatura(http.client.HTTPConnection):
	def connect(self):
		self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
		self.sock.settimeout(self.timeout)
		self.sock.connect(SOCKET)


def _cere(metoda, cale, corp=None):
	c = _Legatura('local-tailscaled.sock', timeout=10)
	try:
		c.request(metoda, '/localapi/v0/' + cale, None if corp is None else json.dumps(corp))
		r = c.getresponse()
		text = r.read().decode('utf-8', 'replace')
		if r.status >= 300:
			raise OSError('%s: %s %s' % (cale, r.status, text[:200]))
		return json.loads(text) if text.strip().startswith('{') else {}
	finally:
		c.close()


def retea_locala():
	"""The network of the cable or Wi-Fi card, for example 192.168.1.0/24; empty when the receiver has no address."""
	import fcntl
	from Components.HdsRetea import _ruta_castigatoare
	placi = [_ruta_castigatoare() or ''] + sorted(os.listdir(SYS_NET))
	s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
	try:
		for placa in placi:
			if not placa or placa.startswith(STRAINE):
				continue
			cerere = struct.pack('256s', placa[:15].encode('ascii', 'replace'))
			try:
				# SIOCGIFADDR, SIOCGIFNETMASK
				adresa, masca = (socket.inet_ntoa(fcntl.ioctl(s.fileno(), cod, cerere)[20:24]) for cod in (0x8915, 0x891b))
			except OSError:
				continue
			return str(ipaddress.IPv4Network('%s/%s' % (adresa, masca), strict=False))
	finally:
		s.close()
	return ''


def _preferinte(**p):
	"""Changes only the given preferences; `tailscale up` would ask for all of them again and refuse (the reconnect of 0.8.1)."""
	corp = dict(p)
	corp.update((k + 'Set', True) for k in p)
	return _cere('PATCH', 'prefs', corp)


def citeste():
	conf = P.citeste_conf(CONF)
	rez = dict(GOL, instalat=os.path.isfile(INIT), pornit=conf.get('enabled') == '1', retea=conf.get('lan', ''))
	if rez['instalat'] and rez['pornit'] and os.path.exists(SOCKET):
		date = _cere('GET', 'status')
		rez.update(stare=str(date.get('BackendState') or ''), adrese=list(date.get('TailscaleIPs') or []),
			legatura=str(date.get('AuthURL') or ''))
	return rez


def _porneste():
	if P.comanda([INIT, 'enable'], 60):
		raise RuntimeError(_('Tailscale nu a pornit pe acest receptor.'))
	lan = P.citeste_conf(CONF).get('lan', '')
	# without iptables: many receiver kernels do not have it; the local network goes through the daemon itself
	preferinte = dict(NetfilterMode=0, AdvertiseRoutes=[x for x in lan.split(',') if x])
	rez = citeste()
	for _i in range(40):
		if rez['stare'] not in ('', 'NoState'):
			break
		time.sleep(0.25)
		rez = citeste()
	if rez['stare'] == 'NeedsLogin':
		# the login itself turns the network on; asking for both starts two logins that disturb each other
		_preferinte(**preferinte)
		if not rez['legatura']:
			_cere('POST', 'login-interactive')
	else:
		# also for an account linked in 0.8.1, whose saved settings still ask for iptables
		_preferinte(WantRunning=True, **preferinte)
	for _i in range(40):
		rez = citeste()
		if rez['stare'] in ('Running', 'NeedsMachineAuth') or rez['legatura']:
			break
		time.sleep(0.25)
	return rez


def executa(actiune, valoare=''):
	if actiune == 'instaleaza':
		P.instaleaza(PACHET)
	elif actiune == 'porneste':
		return _porneste()
	elif actiune == 'opreste':
		# the account stays linked; stopping the daemon is enough, also when it does not answer any more
		if P.comanda([INIT, 'disable'], 30):
			raise RuntimeError(_('Tailscale nu s-a oprit. Apasă din nou.'))
	elif actiune == 'retea':
		lan = ''
		if not P.citeste_conf(CONF).get('lan'):
			lan = retea_locala()
			if not lan:
				raise RuntimeError(_('Receptorul nu are acum o adresă în rețeaua locală.'))
		if citeste()['stare']:
			_preferinte(AdvertiseRoutes=[lan] if lan else [])
		P.scrie_conf(CONF, lan=lan)
	elif actiune != 'citeste':
		raise ValueError(actiune)
	return citeste()


manager = P.Manager(executa, GOL, 'HdsTailscale')


def text(s):
	if s.get('lucreaza'):
		return _('Un moment...')
	if s['eroare']:
		return s['eroare']
	if not s['instalat']:
		return _('Programul Tailscale nu este instalat încă. Apasă pe Instalează.')
	if not s['pornit']:
		return _('Tailscale este oprit.')
	if s['stare'] == 'Running':
		return _('Conectat. Adresa receptorului: %s') % (s['adrese'][0] if s['adrese'] else '-')
	if s['legatura']:
		return _('Scanează codul cu telefonul și intră în contul tău Tailscale. După aceea receptorul se conectează singur.')
	if s['stare'] == 'NeedsLogin':
		return _('Receptorul nu este legat de contul tău Tailscale. Apasă pe Leagă contul.')
	if s['stare'] == 'NeedsMachineAuth':
		return _('Așteaptă aprobarea: în contul tău Tailscale aprobă receptorul.')
	return _('Se conectează...')
