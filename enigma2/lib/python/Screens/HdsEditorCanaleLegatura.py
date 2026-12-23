# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Link of channel editor screens on TV (Screens/HdsEditorCanale*.py) with the common part of the editor
(Components/HdsEditorCanale*.py: data, operations, undo, backup, save; same for the web page). Screens call only
methods from here; their names are those from cereri-tv.md, and each passes to the common part function that does the
same thing. The module does not import enigma: it is tested on PC with a fake common part
(tests/test_editor_canale_tv_*.py, through `foloseste(modul)`)."""

_MODUL = {}


def _jurnal(text):
	print('[HdsEditorCanaleLegatura] %s' % text)


def foloseste(modul):
	"""Common part provided manually (PC tests)."""
	_MODUL['m'] = modul


def nucleu():
	"""Common part module, or None when missing (then editor entries are not shown)."""
	if 'm' in _MODUL:
		return _MODUL['m']
	try:
		from Components import HdsEditorCanale as m
	except ImportError as e:
		_jurnal('partea comuna lipseste: %s' % e)
		m = None
	_MODUL['m'] = m
	return m


def disponibil():
	return nucleu() is not None


def buchet_automat(buchet_id):
	"""Text for the user when the bouquet is automatically rebuilt by another image module (DAB+ / DVB-T2 from satellite, DVB-I,
	last scan), otherwise ''."""
	m = nucleu()
	f = getattr(m, 'buchet_automat', None) if m is not None else None
	if f is None or not buchet_id:
		return ''
	try:
		return f(buchet_id) or ''
	except Exception as e:
		_jurnal('buchet_automat: %r' % (e,))
		return ''


def _mesaj(e):
	f = getattr(e, 'mesaj', None)
	if callable(f):
		try:
			return f()
		except Exception:
			pass
	return str(e)


class Ocupat(Exception):
	"""List is open for editing elsewhere (web interface), or the session is working now (reading, saving).
	message: text for the user; unsaved: how many unsaved changes the other session has; now: it is this session,
	busy with a background task (reading, saving)."""

	def __init__(self, cine=None, mesaj='', nesalvate=0, acum=False):
		Exception.__init__(self, mesaj)
		self.cine = cine
		self.mesaj = mesaj
		self.nesalvate = nesalvate
		self.acum = acum


class Eroare(Exception):
	"""An operation that cannot be performed; the message is for the user (translated)."""


class Preluat(Eroare):
	"""The session was taken over by the web interface: the screen is closing."""


def _ridica(e):
	"""Common part exceptions -> Busy / Taken over / Error (of screens)."""
	m = nucleu()
	if m is not None:
		if isinstance(e, getattr(m, 'Ocupat', ()) or ()):
			cine = getattr(e, 'cine', None)
			# who is "tv" / "web" when the list is open on the other side (TV or web); otherwise, the editor here is now
			# working in the background.
			acum = not isinstance(cine, str)
			raise Ocupat(None if acum else cine, _mesaj(e), getattr(e, 'nesalvate', 0) or 0, acum=acum)
		if isinstance(e, getattr(m, 'Preluat', ()) or ()):
			raise Preluat(_mesaj(e))
		if isinstance(e, getattr(m, 'Eroare', ()) or ()):
			raise Eroare(_mesaj(e))
	raise e


def _transforma(e):
	try:
		_ridica(e)
	except Exception as x:
		return x
	return e


def unelte():
	"""The common part tools module (Components/HdsEditorCanaleUnelte: archives, m3u), or None."""
	m = nucleu()
	u = getattr(m, 'U', None) if m is not None else None
	if u is not None:
		return u
	try:
		from Components import HdsEditorCanaleUnelte as u
	except ImportError:
		u = None
	return u


# ---------------------------------------------------------------- import and export from the USB stick

DOSAR_IMPORT = '/tmp/hds-editor-tv-import'
MAX_M3U = 8 * 1024 * 1024          # bytes of a m3u file read from the USB stick
EXTENSII_M3U = ('.m3u', '.m3u8')


def e_m3u(cale):
	return (cale or '').lower().endswith(EXTENSII_M3U)


def citeste_m3u(cale):
	"""The text of a m3u from the USB stick (bytes; the common part decodes it); ValueError when it is too large."""
	import os
	if os.path.getsize(cale) > MAX_M3U:
		raise ValueError('m3u prea mare')
	with open(cale, 'rb') as f:
		return f.read()


def despacheteaza(cale):
	"""Archive from the USB stick unpacked into DOSAR_IMPORT (cleared first). -> the folder with the list (lamedb or bouquets.tv)
	or None. Raises Error when the archive cannot be read. On a thread (does not touch the session)."""
	import os
	import shutil
	u = unelte()
	if u is None:
		raise Eroare('')
	limita = getattr(u, 'MAX_ARHIVA', 64 * 1024 * 1024)
	shutil.rmtree(DOSAR_IMPORT, True)
	os.makedirs(DOSAR_IMPORT)
	try:
		if os.path.getsize(cale) > limita:
			raise ValueError('arhiva prea mare')
		with open(cale, 'rb') as f:
			date = f.read()
		rad = u.despacheteaza_arhiva(date, DOSAR_IMPORT)
	except Exception as e:
		_jurnal('arhiva %s: %r' % (cale, e))
		shutil.rmtree(DOSAR_IMPORT, True)
		raise Eroare(_t('Arhiva nu se poate citi (merg zip, tar și tar.gz).'))
	if rad is None:
		shutil.rmtree(DOSAR_IMPORT, True)
	return rad


def ce_are(director):
	"""{services, transponders, bouquets: [(id, name, n, radio)]} of a list from a folder (on a thread)."""
	u = unelte()
	if u is None:
		raise Eroare('')
	return u.ce_are_arhiva(director)


def gaseste_lista(director):
	"""The folder with the list (lamedb or bouquets.tv) from `director` or below it, or None."""
	u = unelte()
	return u.gaseste_lista(director) if u is not None else None


def curata_importul():
	import shutil
	shutil.rmtree(DOSAR_IMPORT, True)


def _t(text):
	try:
		import builtins
		f = builtins.__dict__.get('_')
		return f(text) if f is not None else text
	except Exception:
		return text


class Fir(object):
	"""A function on a separate thread (unpacking an archive, writing to the USB stick); the result comes on the enigma2
	thread via `ceas` (screen's eTimer, watched at 100 ms). sync=True (tests on PC): on the spot."""

	def __init__(self, ceas, sincron=False):
		self.ceas = ceas
		self.sincron = sincron
		self.rez = None
		self.la = None
		ceas.callback.append(self._vezi)

	def merge(self):
		return self.la is not None

	def porneste(self, functie, la_gata, la_eroare):
		self.rez = None
		self.la = (la_gata, la_eroare)

		def lucreaza():
			try:
				self.rez = ('gata', functie())
			except Exception as e:
				self.rez = ('eroare', e)
		if self.sincron:
			lucreaza()
			self._vezi()
			return
		import threading
		t = threading.Thread(target=lucreaza)
		t.daemon = True
		t.start()
		self.ceas.start(100, False)

	def _vezi(self):
		if self.rez is None or self.la is None:
			return
		self.ceas.stop()
		(fel, v), self.rez = self.rez, None
		la, self.la = self.la, None
		(la[0] if fel == 'gata' else la[1])(v)

	def opreste(self):
		self.ceas.stop()
		self.la = None


def deschide_fundal(la_gata, la_eroare, cine='tv', nume=''):
	"""Editing session, with list reading on a common part thread: la_gata(Session) or la_eroare(Busy /
	Error), both on the enigma2 thread."""
	m = nucleu()
	if m is None:
		la_eroare(Eroare(''))
		return

	def gata(s):
		la_gata(Sesiune(s))

	def eroare(e):
		la_eroare(_transforma(e))
	try:
		m.deschide_fundal(cine=cine, nume=nume, la_gata=gata, la_eroare=eroare)
	except Exception as e:
		la_eroare(_transforma(e))


def deschide(cine='tv', nume=''):
	"""On-the-spot variant (tests on PC). -> Session; raises Busy when the web interface is currently editing."""
	m = nucleu()
	if m is None:
		raise Eroare('')
	try:
		return Sesiune(m.deschide(cine=cine, nume=nume))
	except Exception as e:
		_ridica(e)


def preia(cine='tv', nume=''):
	"""Takes the web interface session (after the user's prompt); then it opens again with deschide_fundal."""
	m = nucleu()
	if m is None:
		return False
	try:
		m.preia(cine=cine, nume=nume)
		return True
	except Exception as e:
		_jurnal('preia: %r' % (e,))
		return False


def ocupat_de():
	m = nucleu()
	try:
		return m.ocupat_de() if m is not None else None
	except Exception as e:
		_jurnal('ocupat_de: %r' % (e,))
		return None


def asculta(functie, da=True):
	"""function(type, data) after "saved", "returned", "taken over" (common part, E.listen)."""
	m = nucleu()
	if m is None:
		return
	try:
		if da:
			m.asculta(functie)
		else:
			m.nu_mai_asculta(functie)
	except Exception as e:
		_jurnal('asculta: %r' % (e,))


class Sesiune(object):
	"""Common part session seen by screens. Each method is a pass; common part exceptions exit as Error or
	Busy."""

	def __init__(self, s):
		self.s = s

	def _f(self, nume, *a, **k):
		try:
			return getattr(self.s, nume)(*a, **k)
		except (Ocupat, Eroare):
			raise
		except Exception as e:
			_ridica(e)

	def __getattr__(self, nume):
		"""Other common part operations (alternatives, satellites, flags, details, comparison...), with its
		exceptions made Error / Busy; an operation that the common part does not have raises AttributeError (screens
		ask `are` first)."""
		if nume.startswith('_'):
			raise AttributeError(nume)
		f = getattr(self.s, nume)
		if not callable(f):
			return f

		def trecere(*a, **k):
			return self._f(nume, *a, **k)
		return trecere

	def unealta(self, functie, la_gata, la_eroare):
		"""function() (a tool that only reads the list) on the common part tools thread, when it has one; the result comes on the
		enigma2 thread. Without it, on the spot."""
		fundal = getattr(self.s, '_unealta_fundal', None)
		if fundal is not None:
			try:
				fundal(functie, la_gata, lambda e: la_eroare(_transforma(e)))
				return
			except Exception as e:
				la_eroare(_transforma(e))
				return
		try:
			rez = functie()
		except Exception as e:
			la_eroare(_transforma(e))
			return
		la_gata(rez)

	def refs_si_nume(self):
		"""References (channels and streams in bouquets) and channel names from the list, for unused logos."""
		d = getattr(self.s, 'd', None)
		if d is not None:
			refs = [sv.ref for sv in d.lamedb.servicii.values()]
			for b in d.buchete.values():
				refs.extend(i.ref for i in b.intrari if i.fel == 'flux')
			return refs, [sv.nume for sv in d.lamedb.servicii.values()]
		canale = self._f('toate', None)
		return [c.ref for c in canale], [c.nume for c in canale]

	# ------------------------------------------------------------ session
	def inchide(self):
		try:
			self.s.inchide()
		except Exception as e:
			_jurnal('inchide: %r' % (e,))

	def lucreaza(self):
		f = getattr(self.s, 'lucreaza', None)
		try:
			return bool(f()) if f is not None else False
		except Exception:
			return False

	def valida(self):
		f = getattr(self.s, 'valida', None)
		if f is None:
			return True
		try:
			return bool(f())
		except Exception:
			return False

	# ------------------------------------------------------------ bouquets and entries
	def radacina(self, radio=False):
		"""The ID of the bouquet list (bouquets.tv / bouquets.radio), treated as a bouquet whose entries are the bouquets."""
		f = getattr(self.s, 'radacina', None)
		if f is not None:
			return self._f('radacina', radio)
		return 'bouquets.radio' if radio else 'bouquets.tv'

	def buchete(self, radio=False):
		return self._f('buchete', radio)

	def intrari(self, buchet_id):
		return self._f('intrari', buchet_id)

	def buchet(self, buchet_id):
		return self._f('buchet', buchet_id)

	def nelegate(self, radio=None):
		return self._f('nelegate', radio)

	def in_buchete(self, ref):
		return self._f('in_buchete', ref)

	# ------------------------------------------------------------ sources
	def toate(self, radio=False):
		return self._f('toate', radio)

	def sateliti(self, radio=False):
		return self._f('sateliti', radio)

	def nume_satelit(self, poz):
		"""Satellite name from satellites.xml ("Astra 1N"), or '' when unknown."""
		f = getattr(self.s, 'nume_satelit', None)
		try:
			return (f(poz) or '') if f is not None else ''
		except Exception:
			return ''

	def din_satelit(self, poz, radio=False):
		return self._f('din_satelit', poz, radio)

	def furnizori(self, radio=False):
		return self._f('furnizori', radio)

	def din_furnizor(self, nume, radio=False):
		return self._f('din_furnizor', nume, radio)

	def serviciu(self, ref):
		return self._f('serviciu', ref)

	def transpondere(self, radio=False):
		"""Transponders with channels of the list type (TV / radio), from west to east and by frequency."""
		return [t for t in self._f('transpondere', None, radio) if getattr(t, 'n', 1)]

	def din_transponder(self, tp_cheie):
		return self._f('din_transponder', tp_cheie)

	def cauta(self, text, radio=False, chei=None):
		"""Name, provider, SID, and frequency (common part, as in web); keys = only these services. As in web and:
		a reference (1:0:19:...) gives its channel; "*" and "?" match the whole name ("*sport" = ends with sport);
		when nothing is found, one wrong, missing, extra letter or two adjacent swapped in words of 4+ letters.
		Names starting with the text come first (HdsEditorCanaleLogica.ordine_cautare)."""
		from Screens import HdsEditorCanaleLogica as L
		t = (text or '').strip()
		if L.e_referinta(t):
			c = self._f('serviciu', t)
			return [c] if c is not None and (radio is None or (getattr(c, 'tip', '') == 'radio') == bool(radio)) else []
		if '*' in t or '?' in t:
			canale = [c for c in self._f('toate', radio) if chei is None or getattr(c, 'cheie', None) in chei]
			return L.ordine_cautare([c for c in canale if L.potrivire_tipar(getattr(c, 'nume', ''), t)], t.strip('*?'))
		rez = self._f('cauta', text, radio, chei)
		if not rez and L.cuvinte_simple(t):
			canale = [c for c in self._f('toate', radio) if chei is None or getattr(c, 'cheie', None) in chei]
			rez = L.cauta_tolerant(canale, t)
		return L.ordine_cautare(rez, text)

	def are_flux_nou(self):
		return hasattr(self.s, 'flux_nou')

	def flux_nou(self, buchet_id, la, adresa, nume):
		return self._f('flux_nou', buchet_id, la, adresa, nume)

	# ------------------------------------------------------------ operations (each with undo)
	def adauga(self, buchet_id, refs, la=None):
		return self._f('adauga', buchet_id, list(refs), la=la)

	def muta(self, buchet_id, indici, la):
		return self._f('muta', buchet_id, list(indici), la)

	def muta_in(self, din_id, indici, in_id, la=None):
		return self._f('muta_in', din_id, list(indici), in_id, la=la)

	def copiaza(self, din_id, indici, in_id, la=None):
		return self._f('copiaza', din_id, list(indici), in_id, la=la)

	def scoate(self, buchet_id, indici):
		return self._f('scoate', buchet_id, list(indici))

	def redenumeste(self, buchet_id, indice, nume):
		return self._f('redenumeste', buchet_id, indice, nume)

	def redenumeste_serviciu(self, ref, nume):
		return self._f('redenumeste_serviciu', ref, nume)

	def redenumeste_buchet(self, buchet_id, nume):
		return self._f('redenumeste_buchet', buchet_id, nume)

	def ascunde(self, refs, da=True):
		return self._f('ascunde', list(refs), da)

	def blocheaza(self, refs, da=True):
		return self._f('blocheaza', list(refs), da)

	def blocheaza_buchet(self, buchet_id, da=True):
		return self._f('blocheaza_buchet', buchet_id, da)

	def marcaj_nou(self, buchet_id, la, nume, numerotat=False):
		return self._f('marcaj_nou', buchet_id, la, nume, numerotat=numerotat)

	def spatiu_nou(self, buchet_id, la):
		return self._f('spatiu_nou', buchet_id, la)

	def buchet_nou(self, nume, radio=False, parinte=None, la=None, refs=None):
		return self._f('buchet_nou', nume, radio=radio, parinte=parinte, la=la, refs=refs)

	def buchet_din(self, fel, valoare, radio=False, nume=None):
		return self._f('buchet_din', fel, valoare, radio=radio, nume=nume)

	def leaga_buchet(self, buchet_id, parinte=None, la=None):
		return self._f('leaga_buchet', buchet_id, parinte=parinte, la=la)

	def sterge_buchet(self, buchet_id):
		return self._f('sterge_buchet', buchet_id)

	def sorteaza(self, buchet_id, dupa='nume', indici=None, invers=False):
		return self._f('sorteaza', buchet_id, dupa=dupa, indici=indici, invers=invers)

	def sterge_servicii(self, refs):
		return self._f('sterge_servicii', list(refs))

	def are(self, nume):
		"""The common part has the operation (MENU rows appear only then)."""
		return hasattr(self.s, nume)

	def scoate_din_toate(self, refs):
		"""Channels removed from all bouquets (remain in the receiver list) -> how many rows."""
		return self._f('scoate_din_toate', list(refs))

	def copiaza_buchet(self, buchet_id, nume=None):
		return self._f('copiaza_buchet', buchet_id, nume)

	def ascunde_buchet(self, buchet_id, da=True):
		return self._f('ascunde_buchet', buchet_id, da)

	def are_import(self):
		"""Import from the USB stick (m3u, archive, folder) is in the common part."""
		return hasattr(self.s, 'importa_m3u') and hasattr(self.s, 'importa_dosar') and unelte() is not None

	def are_export(self):
		u = unelte()
		return hasattr(self.s, 'text_fisiere') and u is not None and hasattr(u, 'arhiva_listei')

	def importa_m3u(self, text, nume, radio=False, pe_grupe=False):
		return self._f('importa_m3u', text, nume, radio, pe_grupe)

	def importa_alese(self, director, buchete, mod='uneste'):
		"""Only chosen bouquets of a list: their missing channels added (lamedb unit, nothing deleted) and
		bouquets placed ("replace" mode: as in archive; "merge": only missing rows). Two steps of the common
		part; if the second fails, the first is undone (list remains as it was)."""
		inainte = self._f('nesalvate'), self._f('de_anulat')
		self._f('importa_dosar', director, ('lamedb',), None, 'uneste')
		facut = (self._f('nesalvate'), self._f('de_anulat')) != inainte
		try:
			return self._f('importa_dosar', director, ('buchete',), list(buchete), mod)
		except Exception:
			if facut:
				self._f('anuleaza')
			raise

	def importa_dosar(self, director, mod='inlocuieste'):
		"""List from folder (lamedb and bouquets): "replace" or "merge" mode (only what is missing) -> {services,
		transponders, bouquets}."""
		return self._f('importa_dosar', director, ('lamedb', 'buchete'), None, mod)

	def arhiva(self, fel='tar.gz'):
		"""Current list (with unsaved changes) as archive etc/enigma2 + etc/tuxbox, as in web export."""
		try:
			return unelte().arhiva_listei(self.s, fel)
		except Exception as e:
			_ridica(e)

	def exporta_m3u(self, buchet_id, gazda='', port=8001):
		return self._f('exporta_m3u', buchet_id, gazda, port)

	def schimbari(self):
		"""Summary before saving ({} when the common part does not have it or crashes)."""
		f = getattr(self.s, 'schimbari', None)
		try:
			return (f() or {}) if f is not None else {}
		except Exception as e:
			_jurnal('schimbari: %r' % (e,))
			return {}

	def anuleaza(self):
		return self._f('anuleaza')

	def reface(self):
		return self._f('reface')

	def de_anulat(self):
		return self._f('de_anulat')

	def de_refacut(self):
		return self._f('de_refacut')

	def nesalvate(self):
		try:
			return int(self.s.nesalvate() or 0)
		except Exception as e:
			_jurnal('nesalvate: %r' % (e,))
			return 0

	# ------------------------------------------------------------ saving and backups
	def salveaza_fundal(self, la_gata, la_eroare):
		"""Backup, writing, reloading lists (and the list from the TV) on a common part thread; la_gata(Backup)
		/ la_eroare(Error) on the enigma2 thread."""
		try:
			self.s.salveaza_fundal(la_gata, lambda e: la_eroare(_transforma(e)))
		except Exception as e:
			la_eroare(_transforma(e))

	def salveaza(self):
		return self._f('salveaza')

	def copii(self):
		return self._f('copii')

	def intoarce_fundal(self, copie_id, la_gata, la_eroare):
		try:
			self.s.intoarce_fundal(copie_id, la_gata, lambda e: la_eroare(_transforma(e)))
		except Exception as e:
			la_eroare(_transforma(e))

	# ------------------------------------------------------------ tools
	def canale_test(self, radio=None):
		return self._f('canale_test', radio)

	def dubluri(self):
		return self._f('dubluri')

	def referinte_moarte(self):
		return self._f('referinte_moarte')

	def repara_moarte(self, randuri):
		return self._f('repara_moarte', list(randuri))
