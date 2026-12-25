# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""What Tailscale and ZeroTier have in common (ZTT2112A): the small settings file, the one-press installation and the worker thread
that both the TV screen and the web page use. Nothing here runs while the two are off."""
import builtins
import os
import subprocess
import threading
import time


def _(text):
	"""The language of the interface, put in builtins by Components/Language.py. gettext.gettext asks a catalogue that does not exist: nothing was translated."""
	return getattr(builtins, "_", str)(text)


def citeste_conf(cale):
	"""key=value lines, the same file the init script reads."""
	try:
		with open(cale, encoding='utf-8') as f:
			return dict(r.rstrip('\n').split('=', 1) for r in f if '=' in r)
	except (OSError, UnicodeError):
		return {}


def scrie_conf(cale, **schimbari):
	"""Changes only the given keys; an empty value removes the key. The file has the identity in it, so only root reads it."""
	conf = citeste_conf(cale)
	conf.update(schimbari)
	os.makedirs(os.path.dirname(cale), exist_ok=True)
	nou = cale + '.nou'
	with os.fdopen(os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
		f.write(''.join('%s=%s\n' % x for x in conf.items() if x[1]))
		f.flush()
		os.fsync(f.fileno())
	os.replace(nou, cale)


def comanda(argv, termen):
	return subprocess.run(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=termen).returncode


def instaleaza(pachet):
	"""From the signed feed, with its dependencies; on the receivers with little memory it goes on the stick."""
	from Components import HdsLimbaRestaurare as R
	rez = R._instaleaza('/', [pachet])
	if pachet in rez['puse']:
		return
	if rez['loc'] or rez.get('asteapta_stick'):
		raise RuntimeError(_('Nu încape în memoria receptorului. Pune un stick USB și apasă din nou.'))
	if rez['amanat']:
		raise RuntimeError(_('Receptorul nu are internet acum sau tocmai instalează alt pachet. Apasă din nou peste un minut.'))
	raise RuntimeError(_('Pachetul nu s-a instalat. Verifică în Extensii sursa de pachete a receptorului.'))


class Manager:
	"""One operation at a time, on its own thread; stare() never waits."""

	def __init__(self, executa, gol, nume):
		self.executa, self.nume = executa, nume
		self.lacat = threading.Lock()
		self.date = dict(gol, eroare='', ocupat=False)
		self.ultima = 0
		# a key pressed while the screen is only reading the state waits for that read, it is not lost
		self.urmeaza = None

	def stare(self):
		with self.lacat:
			return dict(self.date)

	def cere(self, actiune='citeste', valoare=''):
		citire = actiune == 'citeste'
		with self.lacat:
			if self.date['ocupat']:
				if citire or self.date.get('lucreaza') or self.urmeaza:
					return citire
				self.urmeaza = (actiune, valoare)
				self.date.update(eroare='', lucreaza=True)
				return True
			if citire and self.ultima and time.monotonic() - self.ultima < 2:
				return True
			# the screen reads all the time: a read neither hides the last error nor shows "working"
			self.date['ocupat'] = True
			if not citire:
				self.date.update(eroare='', lucreaza=True)

		def lucru():
			try:
				rez = dict(self.executa(actiune, valoare))
			except Exception as e:
				print('[%s] %s: %r' % (self.nume, actiune, e))
				rez = dict(stare=self.date.get('stare')) if citire else dict(eroare=str(e) if isinstance(e, RuntimeError) else
					_('Operația nu s-a încheiat. Apasă din nou.'))
			with self.lacat:
				if citire and rez.get('stare') != self.date.get('stare'):
					# the state moved on: an older error no longer describes it
					rez['eroare'] = ''
				self.date.update(rez, ocupat=False, lucreaza=False)
				self.ultima = time.monotonic()
				urmeaza, self.urmeaza = self.urmeaza, None
			if urmeaza:
				self.cere(*urmeaza)
		try:
			threading.Thread(target=lucru, name=self.nume, daemon=True).start()
		except RuntimeError:
			with self.lacat:
				self.date.update(ocupat=False, lucreaza=False)
			return False
		return True
