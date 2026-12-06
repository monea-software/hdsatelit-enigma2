# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Cautare de rezerva cand furnizorul afiselor unei teme nu gaseste o imagine."""
import os
import threading
import time
from collections import OrderedDict



def _(text):
    """Traducerea mesajelor la folosire; uneltele PC pastreaza sursa."""
    try:
        from builtins import _ as translate
    except ImportError:
        return text
    return translate(text)

_lacat = threading.Lock()
_incercate = OrderedDict()
_ultima = -10.0


def _imagine(cale):
	try:
		if os.path.islink(cale) or not 4 <= os.path.getsize(cale) <= 3 * 1024 * 1024:
			return False
		with open(cale, 'rb') as f:
			return f.read(3) == b'\xff\xd8\xff'
	except (OSError, TypeError):
		return False


def cautaRezerva(cale, titlu, scurt='', lung=''):
	"""Numai pe lucratorul existent. Fara chei si fara alegere arbitrara intre filme."""
	global _ultima
	if threading.current_thread() is threading.main_thread():
		return False
	if not isinstance(cale, str) or not os.path.isabs(cale) or not cale.lower().endswith('.jpg'):
		return False
	if _imagine(cale):
		return True
	dosar = os.path.dirname(cale)
	if os.path.realpath(dosar) != dosar or os.path.islink(cale) or os.path.basename(dosar) != 'poster':
		return False
	if not (dosar.startswith('/media/') or dosar == '/tmp/poster'):
		return False
	from Components import HdsDespreFilm as D
	limba = D.limbaMeniului()
	cheie = (titlu, scurt, lung, limba)
	if not _lacat.acquire(False):
		return False
	tmp = ''
	try:
		acum = time.monotonic()
		if acum - _incercate.get(cheie, -3601) < 3600 or acum - _ultima < 10:
			return False
		_ultima = acum
		_incercate[cheie] = acum
		_incercate.move_to_end(cheie)
		while len(_incercate) > 128:
			_incercate.popitem(last=False)
		rez = D.cauta(D.dinText(titlu, scurt, lung), limba=limba, cheie='')
		if rez.get('stare') != 'gata':
			return False
		adresa = (rez.get('fisa') or {}).get('afis_adresa')
		poza = D.aduAfis(adresa) if adresa else ''
		if not _imagine(poza):
			return False
		import tempfile
		fd, tmp = tempfile.mkstemp(prefix='.hds-afis-', dir=dosar)
		with os.fdopen(fd, 'wb') as out, open(poza, 'rb') as src:
			out.write(src.read(3 * 1024 * 1024 + 1))
		if not _imagine(tmp):
			return False
		if not _imagine(cale) and not os.path.islink(cale):
			os.replace(tmp, cale)
		return _imagine(cale)
	except Exception as e:
		print('[HdsPostereCompat] cautarea de rezerva: %s' % type(e).__name__)
		return False
	finally:
		if tmp:
			try:
				os.unlink(tmp)
			except OSError:
				pass
		_lacat.release()


def adapteaza(modul):
	"""Contractul MXPosterX: search_tmdb -> downloadData2, rezultat (reusit, mesaj)."""
	clasa = getattr(modul, 'MXPosterXDownloadThread', None)
	if clasa is None or getattr(clasa, '_hds_rezerva_afis', False):
		return
	cauta = getattr(clasa, 'search_tmdb', None)
	date = getattr(clasa, 'downloadData2', None)
	if not callable(cauta) or not callable(date):
		return
	local = threading.local()

	def cautare(self, cale, titlu, scurt, lung, channel=None):
		local.activ = True
		local.rezultat = None
		try:
			try:
				rez = cauta(self, cale, titlu, scurt, lung, channel)
			except Exception:
				rez = (False, '')
			# Un HTTP bun poate avea zero rezultate; verdictul descarcarii are prioritate.
			r = local.rezultat if local.rezultat is not None else rez
			if isinstance(r, tuple) and r and r[0]:
				return r
			if cautaRezerva(cale, titlu, scurt, lung):
				return True, _('HD Satelit: afis gasit prin cautarea de rezerva')
			return False, _('HD Satelit: cautarea nu a gasit un afis sigur')
		finally:
			local.activ = False
			local.rezultat = None

	def descarcare(self, raspuns):
		rez = date(self, raspuns)
		if getattr(local, 'activ', False):
			local.rezultat = rez if rez is not None else (False, '')
		return rez

	clasa.search_tmdb = cautare
	clasa.downloadData2 = descarcare
	clasa._hds_rezerva_afis = True
