# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""JSON DAB citit pe lucrator; metoda originala construieste UI pe UI."""
from functools import wraps
import glob
import io
import json
import os
import threading


def _cheie(cale):
	return os.path.normcase(os.path.abspath(os.fspath(cale)))


def _semn(cale):
	try:
		s = os.stat(cale)
		return s.st_ino, s.st_size, s.st_mtime_ns
	except OSError:
		return None


def _fotografie(plugin):
	date, semne = {}, {}
	tinta = getattr(plugin, 'ELENCHI', '')
	cai = []
	for dosar in (getattr(plugin, 'QUI', ''), tinta):
		if dosar:
			semne[dosar] = _semn(dosar)
			cai.extend(glob.glob(os.path.join(dosar, '*.json')))
	if getattr(plugin, 'FREQUENZE', ''):
		cai.append(plugin.FREQUENZE)
	for cale in dict.fromkeys(cai):
		semne[cale] = _semn(cale)
		continut = None
		try:
			with open(cale, encoding='utf-8') as f:
				continut = f.read()
			valoare = True, json.loads(continut), continut
		except (OSError, ValueError) as e:
			valoare = False, e, continut
		date[_cheie(cale)] = valoare
		# Originalul muta listele vechi in ELENCHI inaintea citirii.
		if tinta and os.path.dirname(cale) != tinta and cale != getattr(plugin, 'FREQUENZE', ''):
			dest = os.path.join(tinta, os.path.basename(cale))
			if not os.path.exists(dest):
				date[_cheie(dest)] = valoare
	return date, semne


def adapteaza(plugin, reactor=None):
	if getattr(plugin, '__name__', '') != 'Plugins.Extensions.PantaSatDAB.plugin':
		return False
	cls = getattr(plugin, 'PantaSatDAB', None)
	if cls is None or getattr(cls, '_hdsListe', False):
		return False
	if not all(callable(getattr(cls, n, None)) for n in ('carica', 'avvio_diretto', 'alla_chiusura')):
		return False
	if reactor is None:
		from twisted.internet import reactor
	carica, diretto, chiusura = cls.carica, cls.avvio_diretto, cls.alla_chiusura
	absent = object()

	def stare(e):
		if not hasattr(e, '_hdsListeStare'):
			e._hdsListeStare = dict(generatie=0, astept=False, inchis=False, direct=False)
		return e._hdsListeStare

	@wraps(carica)
	def incarca(e, *args, **kwargs):
		s = stare(e)
		if s['inchis']:
			return
		s['generatie'] += 1
		generatie = s['generatie']
		s['astept'] = True
		for n in ('albero', 'da_scansionare'):
			if not hasattr(e, n):
				setattr(e, n, {})

		def publica(date, semne):
			ui = threading.get_ident()
			if s['inchis'] or generatie != s['generatie']:
				return
			if any(_semn(p) != semn for p, semn in semne.items()):
				incarca(e, *args, **kwargs)
				return
			s['astept'] = False
			vechi_open = getattr(plugin, 'open', absent)
			open_real = open if vechi_open is absent else vechi_open
			json_real = plugin.json

			def deschide(cale, mode='r', *a, **k):
				if threading.get_ident() == ui and mode in ('r', 'rt') and _cheie(cale) in date:
					bun, rezultat, continut = date[_cheie(cale)]
					if continut is None:
						raise rezultat
					f = io.StringIO(continut)
					f.name = os.fspath(cale)
					return f
				return open_real(cale, mode, *a, **k)

			class JsonFotografie:
				def __getattr__(self, n):
					return getattr(json_real, n)

				def load(self, f, *a, **k):
					cale = getattr(f, 'name', '')
					if threading.get_ident() == ui and not a and not k and _cheie(cale) in date:
						bun, rezultat, continut = date[_cheie(cale)]
						if not bun:
							raise rezultat
						return rezultat
					return json_real.load(f, *a, **k)

			plugin.open, plugin.json = deschide, JsonFotografie()
			try:
				carica(e, *args, **kwargs)
			finally:
				plugin.json = json_real
				if vechi_open is absent:
					del plugin.open
				else:
					plugin.open = vechi_open
			if s['direct']:
				s['direct'] = False
				diretto(e)

		def citeste():
			date, semne = _fotografie(plugin)
			reactor.callFromThread(publica, date, semne)
		try:
			reactor.callInThread(citeste)
		except Exception:
			s['astept'] = False
			raise

	@wraps(diretto)
	def avvio(e, *a, **k):
		if stare(e)['astept']:
			stare(e)['direct'] = True
			return
		return diretto(e, *a, **k)

	@wraps(chiusura)
	def inchide(e, *a, **k):
		s = stare(e)
		s['inchis'], s['astept'] = True, False
		s['generatie'] += 1
		return chiusura(e, *a, **k)

	cls.carica, cls.avvio_diretto, cls.alla_chiusura = incarca, avvio, inchide
	cls._hdsListe = True
	return True
