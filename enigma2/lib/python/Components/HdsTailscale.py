# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Tailscale original, controlat prin CLI; TV si web folosesc acelasi lucrator."""
import ipaddress
import json
import os
import subprocess
import threading
import time
from gettext import gettext as _

CLI = '/usr/bin/tailscale'
INIT = '/etc/init.d/hds-tailscale'
SOCKET = '/run/tailscale/tailscaled.sock'
DOSAR = '/var/lib/tailscale'
FORWARD = '/proc/sys/net/ipv4/ip_forward'


def retele(text):
	"""Retele IPv4 exacte; sirul gol retrage anuntul. Nu ghiceste masca retelei."""
	return ','.join(dict.fromkeys(str(ipaddress.IPv4Network(x.strip())) for x in text.split(',') if x.strip()))


def _comanda(argv, termen=10):
	p = subprocess.run(argv, capture_output=True, timeout=termen)
	return p.returncode, p.stdout.decode('utf-8', 'replace')


def _scrie(nume, text):
	os.makedirs(DOSAR, exist_ok=True)
	cale = os.path.join(DOSAR, nume)
	with open(cale + '.nou', 'w', encoding='utf-8') as f:
		f.write(text)
		f.flush()
		os.fsync(f.fileno())
	os.replace(cale + '.nou', cale)


def _citeste(nume):
	try:
		with open(os.path.join(DOSAR, nume), encoding='utf-8') as f:
			return f.read(4096).strip()
	except OSError:
		return ''


def _forward(pornit):
	"""Se retine numai valoarea sysctl schimbata de alegerea LAN, fara datele contului."""
	if pornit:
		with open(FORWARD, encoding='ascii') as f:
			vechi = f.read().strip()
		if not _citeste('hds-forward-vechi'):
			_scrie('hds-forward-vechi', vechi)
		with open(FORWARD, 'w', encoding='ascii') as f:
			f.write('1\n')
	else:
		vechi = _citeste('hds-forward-vechi')
		if vechi in ('0', '1'):
			with open(FORWARD, encoding='ascii') as f:
				acum = f.read().strip()
			if acum == '1':
				with open(FORWARD, 'w', encoding='ascii') as f:
					f.write(vechi + '\n')
			os.remove(os.path.join(DOSAR, 'hds-forward-vechi'))


def _cli(*args):
	return _comanda([CLI, '--socket=' + SOCKET] + list(args))


def citeste():
	instalat = os.path.isfile(CLI) and os.path.isfile(INIT)
	rez = dict(instalat=instalat, stare='Stopped', adrese=[], legatura='', retele=_citeste('hds-retele'), eroare='')
	if not instalat:
		return rez
	cod, text = _cli('status', '--json')
	if cod:
		if os.path.exists(os.path.join(DOSAR, 'hds-enabled')):
			rez['eroare'] = _('Serviciul Tailscale nu răspunde. Reîncearcă pornirea.')
		return rez
	date = json.loads(text)
	rez['stare'] = str(date.get('BackendState', 'Stopped'))
	rez['adrese'] = list(date.get('TailscaleIPs') or [])
	rez['legatura'] = str(date.get('AuthURL') or '')
	return rez


def executa(actiune, valoare=''):
	if actiune == 'citeste':
		return citeste()
	if actiune == 'instaleaza':
		cod, _text = _comanda(['opkg', 'install', 'hdsatelit-tailscale'], termen=300)
		if cod:
			raise RuntimeError(_('Instalarea Tailscale nu a reușit. Verifică sursa de pachete.'))
	elif actiune == 'porneste':
		cod, _text = _comanda([INIT, 'enable'])
		if cod:
			raise RuntimeError(_('Serviciul Tailscale nu a pornit.'))
		# up fara reset pastreaza preferintele native. Timeoutul lasa autentificarea in daemon.
		cod, _text = _cli('up', '--json', '--timeout=5s')
		rez = citeste()
		if cod and not rez['legatura'] and rez['stare'] != 'Running':
			raise RuntimeError(_('Conectarea Tailscale nu a reușit. Reîncearcă.'))
		return rez
	elif actiune == 'opreste':
		cod, _text = _cli('down')
		if cod:
			raise RuntimeError(_('Tailscale nu a confirmat deconectarea.'))
		cod, _text = _comanda([INIT, 'disable'])
		if cod:
			raise RuntimeError(_('Serviciul Tailscale nu a confirmat oprirea.'))
		_forward(False)
	elif actiune == 'retele':
		nou = retele(valoare)
		vechi = _citeste('hds-retele')
		try:
			if nou:
				_forward(True)
			cod, _text = _cli('set', '--advertise-routes=' + nou)
			if cod:
				raise RuntimeError(_('Tailscale nu a acceptat rețeaua locală.'))
		except Exception:
			if not vechi:
				_forward(False)
			raise
		_scrie('hds-retele', nou)
		if not nou:
			_forward(False)
	else:
		raise ValueError(_('Acțiune Tailscale necunoscută.'))
	return citeste()


class Manager:
	def __init__(self):
		self.lacat = threading.Lock()
		self.date = dict(instalat=False, stare='Stopped', adrese=[], legatura='', retele='', eroare='', ocupat=False)
		self.ultima = 0

	def stare(self):
		with self.lacat:
			rez = dict(self.date)
			rez['adrese'] = list(rez['adrese'])
			return rez

	def cere(self, actiune='citeste', valoare=''):
		if actiune == 'retele':
			try:
				valoare = retele(valoare)
			except ValueError:
				return False
		with self.lacat:
			if self.date['ocupat']:
				return False
			if actiune == 'citeste' and time.monotonic() - self.ultima < 3:
				return True
			self.date['ocupat'], self.date['eroare'] = True, ''
		def lucru():
			try:
				rez = executa(actiune, valoare)
			except Exception as e:
				rez = self.stare()
				rez['eroare'] = str(e) if isinstance(e, RuntimeError) else _('Tailscale nu a încheiat operația. Reîncearcă.')
			with self.lacat:
				self.date.update(rez, ocupat=False)
				self.ultima = time.monotonic()
		try:
			threading.Thread(target=lucru, name='HdsTailscale', daemon=True).start()
		except RuntimeError:
			with self.lacat:
				self.date.update(ocupat=False, eroare=_('Operația Tailscale nu a pornit.'))
			return False
		return True


manager = Manager()


def text(stare):
	if stare['ocupat']:
		return _('Tailscale lucrează...')
	if stare['eroare']:
		return stare['eroare']
	if not stare['instalat']:
		return _('Instalează pachetul Tailscale pentru receptor.')
	if stare['stare'] == 'Running':
		return _('Tailscale este conectat: %s') % ', '.join(stare['adrese'])
	return _('Tailscale este oprit sau așteaptă autentificarea.')
