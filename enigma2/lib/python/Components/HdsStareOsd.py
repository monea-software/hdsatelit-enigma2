# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""A complete output test and a background reader without waiting in the interface."""

import copy
import os
import re
import threading
import time

try:
	import _thread as _fire_joase
except ImportError:  # Python 2.7
	import thread as _fire_joase

from Components.HdsHdmiDate import Perechi, evenimente, are_amhdmi, citeste_amhdmi, iesire_e2osd

try:
	_
except NameError:
	from gettext import gettext as _


TIMP_LOT = 2.0
VARSTA_MAXIMA = 15.0
MAX_OCTETI = 65536
MODURI = ('videomode', 'videomode_50hz', 'videomode_60hz', 'videomode_24hz')
EVENIMENTE = ('HPD', 'RsenCon', 'UnHPD', 'RsenDis')
_ULTIMA = None
_LACAT_CACHE = threading.Lock()


def _text(radacina, relativ):
	try:
		with open(os.path.join(radacina or '/', relativ), 'rb') as fisier:
			return fisier.read(MAX_OCTETI).decode('utf-8', 'replace')
	except (OSError, IOError, UnicodeError):
		return None


def _da(valoare):
	valoare = (valoare or '').strip().upper()
	if valoare in ('YES', 'Y', 'TRUE', '1', 'ON', 'ENABLE', 'ENABLED', 'CONNECTED'):
		return True
	if valoare in ('NO', 'N', 'FALSE', '0', 'OFF', 'DISABLE', 'DISABLED', 'DISCONNECTED'):
		return False
	return None


def _dinSectiune(perechi, cheie, sectiune):
	# val() also allows another section; here strictly the source of the value matters.
	for nume, valoare in perechi.din_sectiune(sectiune):
		if nume.strip().lower() == cheie.lower():
			return valoare.strip() or None
	return None


def _legatura(text):
	perechi = Perechi(text)
	contori = evenimente(text)
	return {
		'conectat': _da(_dinSectiune(perechi, 'HotPlug', 'HWStatus')),
		'rsen': _da(_dinSectiune(perechi, 'Rsen', 'HWStatus')),
		'evenimente': dict((cheie, contori[cheie]) for cheie in EVENIMENTE if cheie in contori),
	}


def _gp0(text):
	"""Output rectangle of GP0; rectangles of other layers are ignored."""
	if not text:
		return None
	sectiune = None
	for rand in text.splitlines():
		grup = re.search(r'\bGP\s*([0-9]+)\b', rand, re.I)
		if grup:
			sectiune = int(grup.group(1))
		elif re.match(r'^\s*[-=]{3,}.*\b(?:GFX|HD|SD|LAYER)\s*[0-9]+\b', rand, re.I):
			sectiune = None
		if sectiune != 0:
			continue
		valoare = re.search(r'\bOutput(?:Rect)?(?:\s*\([^)]*\))?\s*[:=]\s*(.*)', rand, re.I)
		if valoare:
			numere = re.findall(r'(?<![\w.])-?\d+(?![\w.])', valoare.group(1))
			if len(numere) == 4:
				return tuple(int(numar) for numar in numere)
	return None


def _gol(inceput=None):
	return {
		'conectat': None, 'rsen': None, 'evenimente': {},
		'disp': None, 'out_color': None, 'tmds': None, 'gp0': None,
		'moduri': dict((nume, None) for nume in MODURI),
		'msp': False, 'complet': False, 'proaspat': False,
		'inceput': inceput, 'sfarsit': None,
	}


def citeste(radacina='/', urmarire=None):
	"""Reads only necessary nodes; absent fields remain unknown."""
	inceput = time.monotonic()
	proba = _gol(inceput)
	def text(radacina, relativ):
		# A call already entered in the driver cannot be canceled. After the deadline
		# we do not start other reads from the same batch; the next batch tries again.
		if time.monotonic() - inceput > TIMP_LOT:
			return None
		if urmarire is not None:
			urmarire(relativ)
		try:
			return _text(radacina, relativ)
		finally:
			if urmarire is not None:
				urmarire(None)
	if are_amhdmi(radacina):
		proba.update(citeste_amhdmi(radacina, text))
		proba['sfarsit'] = time.monotonic()
		proba['proaspat'] = proba['sfarsit'] - inceput <= TIMP_LOT
		proba['complet'] = proba['complet'] and proba['proaspat']
		return proba
	proba['msp'] = os.path.isdir(os.path.join(radacina or '/', 'proc/msp'))
	if proba['msp']:
		hdmi = text(radacina, 'proc/msp/hdmi0')
		prima = _legatura(hdmi)
		proba.update(prima)
		proba['legatura_inceput'] = prima
		perechi = Perechi(hdmi)
		proba['out_color'] = _dinSectiune(perechi, 'OutColorSpace', 'APPAttr')
		proba['tmds'] = _dinSectiune(perechi, 'TMDSMode', 'HWStatus')
		disp = Perechi(text(radacina, 'proc/msp/disp1'), una_pe_rand=True)
		if 'HDMI0' not in (disp.val('Interface') or '').upper():
			disp = Perechi(text(radacina, 'proc/msp/disp0'), una_pe_rand=True)
		if 'HDMI0' in (disp.val('Interface') or '').upper():
			proba['disp'] = disp.val('Formt/DispMode') or disp.val('Formt') or disp.val('DispMode') or None
		proba['gp0'] = _gp0(text(radacina, 'proc/msp/hifb0'))
	else:
		for nod in ('proc/stb/hdmi/hotplug', 'proc/stb/hdmi/connected', 'proc/stb/video/hdmi_hotplug'):
			proba['conectat'] = _da(text(radacina, nod))
			if proba['conectat'] is not None:
				break
	for nume in MODURI:
		valoare = text(radacina, 'proc/stb/video/' + nume)
		proba['moduri'][nume] = valoare.strip() if valoare is not None else None
	proba['nod_activ'] = not proba['msp'] and iesire_e2osd(text(radacina, 'proc/stb/info/chipset'))
	if proba['msp']:
		ultima_legatura = _legatura(text(radacina, 'proc/msp/hdmi0'))
		proba['legatura_sfarsit'] = ultima_legatura
		proba['tranzitie'] = prima != ultima_legatura
		proba.update(ultima_legatura)
		proba['complet'] = bool(proba['disp'] and proba['out_color'] and proba['tmds']
			and proba['gp0'] is not None and proba['conectat'] is not None
			and proba['rsen'] is not None and not proba['tranzitie'])
	else:
		proba['complet'] = proba['conectat'] is not None and bool(proba['moduri']['videomode'])
	proba['sfarsit'] = time.monotonic()
	proba['proaspat'] = proba['sfarsit'] - inceput <= TIMP_LOT
	return proba


def _porneste_fir(tinta):
	"""A new thread without waiting for it to start: threading.Thread.start waits for the new thread to acquire the Python lock, and while
	another thread holds it, the interface hangs (FRD, package 2206: 2.9s in wait and 3.0s in is_alive, from HDMI guard). Tests can
	replace it."""
	_fire_joase.start_new_thread(tinta, ())


class Cititor(object):
	"""A single active batch, including when a read remains stuck in the driver."""

	def __init__(self, citire=None):
		self._citire = None if citire is citeste else citire
		self._lacat = threading.Lock()
		self._activ = False  # a batch is now reading (instead of is_alive on the thread)
		self._inceput = None
		self._rezultat = None
		self._lot = 0
		self._nod = None
		self._tid = None

	def porneste(self):
		with self._lacat:
			if self._activ:
				return False
			if self._rezultat is not None:
				return False
			self._inceput = time.monotonic()
			self._lot += 1
			self._nod = None
			self._tid = None
			self._activ = True
		try:
			_porneste_fir(self._citeste)
		except Exception:
			with self._lacat:
				self._activ = False
			return False
		return True

	def _citeste(self):
		proba = None
		try:
			try:
				with self._lacat:
					self._tid = getattr(_fire_joase, 'get_native_id', lambda: None)()
				proba = citeste(urmarire=self._urmareste) if self._citire is None else self._citire()
				proba = copy.deepcopy(proba) if isinstance(proba, dict) else _gol(self._inceput)
			except Exception:
				proba = _gol(self._inceput)
			sfarsit = time.monotonic()
			if proba.get('inceput') is None:
				proba['inceput'] = self._inceput
			if proba.get('sfarsit') is None:
				proba['sfarsit'] = sfarsit
			if sfarsit - self._inceput > TIMP_LOT:
				proba['proaspat'] = False
		finally:
			with self._lacat:
				self._rezultat = proba
				self._activ = False
				self._nod = None

	def _urmareste(self, nod):
		with self._lacat:
			self._nod = nod

	def diagnostic(self, acum):
		"""Identify the batch and current read without additional driver access."""
		with self._lacat:
			return 'lot=%d pid=%d tid=%s nod=%s durata=%.1fs inceput=%.3f' % (
				self._lot, os.getpid(), self._tid if self._tid is not None else '-',
				self._nod or '-', max(0.0, acum - self._inceput) if self._inceput is not None else 0.0,
				self._inceput if self._inceput is not None else 0.0)

	def preia(self):
		with self._lacat:
			proba, self._rezultat = self._rezultat, None
		return proba

	def expirat(self, acum):
		with self._lacat:
			return bool(self._activ and self._rezultat is None and acum - self._inceput > TIMP_LOT)


def actualizeaza(proba):
	"""Publish a copy of the finished batch, without additional reads."""
	global _ULTIMA
	if not isinstance(proba, dict):
		return
	with _LACAT_CACHE:
		_ULTIMA = copy.deepcopy(proba)


def ultima():
	"""Copy of the last sample or None; age is measured from the end of the batch."""
	with _LACAT_CACHE:
		proba = copy.deepcopy(_ULTIMA)
	if proba is not None:
		sfarsit = proba.get('sfarsit')
		proba['varsta'] = max(0.0, time.monotonic() - sfarsit) if sfarsit is not None else None
		if proba['varsta'] is None or proba['varsta'] > VARSTA_MAXIMA:
			proba['proaspat'] = False
	return proba


def modRaportat(proba):
	"""Measured output takes priority over the videomode node kept by the driver."""
	disp = (proba.get('disp') or '').split('/', 1)[0].strip()
	m = re.fullmatch(r'(\d+)\s*[*xX]\s*(\d+)_(\d+)', disp)
	if m:
		return '%sp%s' % (m[2], m[3])
	from Components.HdsHdmiDate import mod_tv
	if mod_tv(disp):
		return disp
	moduri = proba.get('moduri') or {}
	if proba.get('nod_activ') and moduri.get('videomode'):
		return moduri['videomode']      # e2osd: the mode on HDMI now, not the one asked for in the rate files
	rate = {v for k, v in moduri.items() if k != 'videomode' and v}
	if len(rate) == 1:
		return next(iter(rate))
	return moduri.get('videomode')


def _dateStare(proba, necunoscut, legatura):
	moduri = proba.get('moduri') or {}
	gp0 = proba.get('gp0')
	contori = proba.get('evenimente') or {}
	return {
		'mod': modRaportat(proba) or necunoscut,
		'nod': moduri.get('videomode') or necunoscut,
		'disp': proba.get('disp') or necunoscut,
		'culoare': proba.get('out_color') or necunoscut,
		'tmds': proba.get('tmds') or necunoscut,
		'gp0': ','.join(str(n) for n in gp0) if gp0 is not None else necunoscut,
		'hz50': moduri.get('videomode_50hz') or necunoscut,
		'hz60': moduri.get('videomode_60hz') or necunoscut,
		'hz24': moduri.get('videomode_24hz') or necunoscut,
		'hpd': legatura.get(proba.get('conectat'), necunoscut),
		'rsen': legatura.get(proba.get('rsen'), necunoscut),
		'proaspat': legatura.get(proba.get('proaspat'), necunoscut),
		'complet': legatura.get(proba.get('complet'), necunoscut),
		'tranzitie': legatura.get(proba.get('tranzitie'), necunoscut),
		'HPD': contori.get('HPD', necunoscut),
		'UnHPD': contori.get('UnHPD', necunoscut),
		'RsenCon': contori.get('RsenCon', necunoscut),
		'RsenDis': contori.get('RsenDis', necunoscut),
	}


def textStare(proba):
	"""Compact row for comparing output before and after a change."""
	if not proba:
		return _('Starea ieșirii nu este disponibilă')
	necunoscut = _('necunoscut')
	legatura = {True: _('da'), False: _('nu'), None: necunoscut}
	text = _('mod %(mod)s | nod videomode %(nod)s | disp %(disp)s | OutColorSpace %(culoare)s | TMDS %(tmds)s | GP0 Output %(gp0)s | rate 50:%(hz50)s 60:%(hz60)s 24:%(hz24)s | hpd %(hpd)s | rsen %(rsen)s | proaspat %(proaspat)s complet %(complet)s tranzitie %(tranzitie)s | HPD %(HPD)s UnHPD %(UnHPD)s RsenCon %(RsenCon)s RsenDis %(RsenDis)s') % _dateStare(proba, necunoscut, legatura)
	return text + _textAmhdmi(proba, necunoscut)


def textJurnal(proba):
	"""Proprietary technical format; neither keys nor status values are translated."""
	if not proba:
		return 'Starea ieșirii nu este disponibilă'
	necunoscut = 'necunoscut'
	legatura = {True: 'da', False: 'nu', None: necunoscut}
	text = 'mod %(mod)s | nod videomode %(nod)s | disp %(disp)s | OutColorSpace %(culoare)s | TMDS %(tmds)s | GP0 Output %(gp0)s | rate 50:%(hz50)s 60:%(hz60)s 24:%(hz24)s | hpd %(hpd)s | rsen %(rsen)s | proaspat %(proaspat)s complet %(complet)s tranzitie %(tranzitie)s | HPD %(HPD)s UnHPD %(UnHPD)s RsenCon %(RsenCon)s RsenDis %(RsenDis)s' % _dateStare(proba, necunoscut, legatura)
	text += _textAmhdmi(proba, necunoscut)
	if proba.get('backend') == 'amhdmitx':
		text += ' audio_activ=%s' % legatura.get((proba.get('sunet') or {}).get('activ'), necunoscut)
	return text


def _textAmhdmi(proba, necunoscut):
	if proba.get('backend') != 'amhdmitx':
		return ''
	audio = proba.get('sunet') or {}
	return ' | backend=amhdmitx VIC=%s biti=%s audio=%s/%s/%sHz EDID=%s moduri_tv=%d' % (
		proba.get('vic') or necunoscut, proba.get('adancime') or necunoscut,
		audio.get('format') or necunoscut, audio.get('canale') or necunoscut,
		audio.get('frecventa') or necunoscut, proba.get('edid', {}).get('nume') or necunoscut,
		len(proba.get('moduri_tv') or ()))
