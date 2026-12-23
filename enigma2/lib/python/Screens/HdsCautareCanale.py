# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Channel search from the channel list (TEXT key, long press OK, "Search channel..." row, MENU > Search channels). Only
in HDSatelit image.

Screen: "Name" row (0-9 keys like SMS, on-screen keyboard, USB keyboard), two-column filters (left: groups
with short options, right: long ones; switches selected with Left/Right and toggled with OK; Up/Down in the same
column, Left from the first option or Right from the last switch to the other column), number of channels found
and results list (OK starts the channel). On a narrow screen (different skin) filters remain in one column.
Filter data and rules are in Components/HdsIndexCanale.py.

Also here: starting collection on viewing (Components/HdsCulegereCanale.py: exact resolution and codec, access, tracks, in
the unique database Components/HdsBazaCanale.py), once, from ChannelSelection.__init__ via porneste_masuratori(session).

Track rows: "Has" (teletext, DVB subtitles / teletext, HbbTV), "Audio format", "Audio" (mono, stereo,
multichannel), "Audio tracks", "Audio language" and "Subtitle", from the tracks database (Components/HdsPisteCanale.py),
and MENU = "Update tracks" (transponder pass, HdsActualizarePiste screen). When searching only radio, image rows
(resolution, video encoding) are hidden. No flickering: filters are redrawn row by row (_putFilters), results
only when changed; empty, number, title and texts are set only when they actually change. "Update tracks"
can also be reached without MENU: button at the end of the "Name" row (Right on "Name", then OK). A pass
stopped or interrupted in the last 24 hours (status in Components/HdsPisteCanale.py, CALE_STARE) can be resumed:
before the usual question, "Continue where left off?" with Continue / From scratch (also on the web page).

enigma2 thread: index (reading lamedb and bouquets, about 1-2 s on receiver with 8000 channels) is done on one
thread, while measurements and tracks are applied on the enigma2 thread in slices of at most FELIE_S (background
preparation, below); the screen shows "Preparing channel list..." until then, and an old index from memory is used
on the spot and replaced when the new one arrives. After boot, the index prepares itself at INCALZIRE_MS. Text search
runs at most once at AMANARE_TEXT_MS: a new letter replaces the one waiting.

Search memory (as long as the interface runs, one for TV list and one for radio list): text, filters, focused row and
channel under the cursor remain after closing the screen; at the next opening (TEXT, long press OK, "Search channel...")
the search returns the same, with the cursor on the currently playing channel if it is among the results. After a channel
is started from results, the channel list automatically reopens the search on its next opening (dupa_zap / de_redeschis,
called from ChannelSelection). Red ("Clear filters") also clears memory: new search, regular list.
"""
from enigma import eListboxPythonMultiContent, eTimer, eRCInput, getPrevAsciiCode, getDesktop, gFont, \
	RT_HALIGN_LEFT, RT_HALIGN_RIGHT, RT_HALIGN_CENTER, RT_VALIGN_CENTER

from Screens.Screen import Screen
from Screens.HelpMenu import HelpableScreen
from Screens.VirtualKeyBoard import VirtualKeyBoard
from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
from Components.ActionMap import ActionMap, HelpableActionMap
from Components.Button import Button
from Components.Label import Label
from Components.MenuList import MenuList
from Components.MultiContent import MultiContentEntryText
from Components import HdsIndexCanale as X
from Components import HdsPisteCanale as P
from Components.HdsCampText import Masura
from Components.HdsTextUnicode import stergeUltimaLitera
from Tools.BoundFunction import boundFunction
from Tools.NumericalTextInput import NumericalTextInput

TITLU = 'Căutare canale'
# screen title (1536 px, HdsBold 40): about 80 characters. Title is written in full, with all filters (a row
# that doesn't fit scrolls, lib/gui/elabel.h); MAX_TITLU and _fitsTitle remain only for measurement.
MAX_TITLU = 74
# background index preparation (see below); False: on the spot, as before (PC tests, without enigma2 loop)
IN_FUNDAL = True
FELIE_S = 0.002            # leaves room for key reading and drawing in the same 0.7.7
# frame (UIF): how many channels per slice step (Index.aplica_treptat; a slice has at least one step). With the usual step
# (HdsIndexCanale.PAS_TREPTAT, 250) a slice held the enigma2 thread for up to 170-280 ms on a SF8008 with 23.920 services
# (channels with rows in the database expand two rows each); with 25, 32-135 ms, at the same sum
PAS_FELIE = 25
# PRF0112C: how long the enigma2 thread waits when Index.aplica_treptat says ASTEPTARE_INDEX (worker HdsIndexAplicare or
# database reading is still working). Before, _tick called next() again and again until FELIE_S: on ZGEMMA H8.2H Plus
# .129 (31552 channels) the enigma2 thread spun 12 ms out of 16 and held the Python lock needed by the worker; preparation
# took 250-690 s after boot, with the spinner and web API unresponsive. Now one look, then the loop sleeps.
ASTEPTARE_MS = 50
INCALZIRE_MS = 1000       # after interface boot: index ready before the first search
AMANARE_TEXT_MS = 180      # text search, at most once in that time; 0 = on the spot
MAX_RANDURI_GATA = 600     # result rows kept pre-built (see HdsCautareCanale._resultRow) digits: lowercase
# letters and digit (names are compared without spaces and signs, so no space needed); 0 and 1 write the digit
# directly
LITERE_SMS = ('0', '1', 'abc2', 'def3', 'ghi4', 'jkl5', 'mno6', 'pqrs7', 'tuv8', 'wxyz9')

# colors from the HDSatelit skin and reserve for another skin (0xRRGGBB, opaque)
CULORI = {
	'text': ('hdsText', 0xF2F4F8),
	'text2': ('hdsText2', 0xC9D2E3),
	'eticheta': ('hdsLabel', 0xAEB9CC),
	'stins': ('hdsDisabled', 0x667085),
	'focus': ('hdsBrandLight', 0x9FB4FF),
	'ales': ('hdsMarked', 0xF5B83D),
	'alesText': ('hdsMarkedText', 0x10162A),
	'pista': ('hdsTrack', 0x2A3350),
	'bun': ('hdsGood', 0x4FD18B),
	'chihlimbar': ('hdsAmber', 0xF5B83D),
	'alb': ('white', 0xFFFFFF),
}


_NIMIC = object()          # "nothing on screen yet" (see HdsCautareCanale._put)
ngettext = X.ngettext      # translated plurals (short name, so xgettext finds the calls)

# two-column filters (Components/HdsIndexCanale.py, same in /search page): row k has group k on the left
# and group k on the right (among visible ones)
COLOANA_STANGA = X.COLOANA_STANGA
COLOANA_DREAPTA = X.COLOANA_DREAPTA
# below this filter list width (at 1920 scale) filters stay in one column, as before
LATIME_DOUA_COLOANE = 1300
# part of the width of the left column (1712 px in skin HDSatelit: 800 on the left, 896 on the right)
PARTE_STANGA = 800.0 / 1712


def _jurnal(text):
	print('[HdsCautareCanale] %s' % text)


def _culoare(cheie):
	nume, implicit = CULORI[cheie]
	try:
		import skin
		c = skin.colorNames.get(nume)
		if c is not None:
			v = c.argb()
			# alpha FF would be read by the list as "template color"; a fully transparent color makes no sense here
			return v & 0xFFFFFF if (v >> 24) == 0xFF else v
	except Exception:
		pass
	return implicit


def _factor():
	try:
		return getDesktop(0).size().width() / 1920.0
	except Exception:
		return 1.0


def _font(alias, nume, marime, inaltime):
	"""(gFont, size, row height) from skin alias (<alias name="HdsCautare..."/>), otherwise scaled reserve
	based on screen width. Text size (config.osd.fontscale, skin._hds_scale) applies to all three, like
	skin.getListFont: before, only the font was scaled, and the row size and height remained those from the skin, so
	box text (positioned with them) would drop and get cut off at the bottom by 110 %. At 100 % nothing changes."""
	try:
		import skin
		scaleaza = getattr(skin, "_hds_scaleaza", int)
		if alias in skin.fonts:
			_n, m, h = skin.fonts[alias]
			return skin.parseFont(alias, ((1, 1), (1, 1))), scaleaza(m), scaleaza(h or inaltime)
	except Exception:
		scaleaza = int
	f = _factor()
	return gFont(nume, scaleaza(int(marime * f))), scaleaza(int(marime * f)), scaleaza(int(inaltime * f))


# ---------------------------------------------------------------- collection on viewing

_culegator = None


def porneste_masuratori(session):
	"""Started once, from ChannelSelection.__init__ (name remains for previous callers). Also from here starts
	index preparation after boot (INCALZIRE_MS), so the first search doesn't wait."""
	porneste_culegator(session)
	_incalzeste()


def porneste_culegator(session):
	"""Unified collection (Components/HdsCulegereCanale.py): resolution and codec, access, PIDs and tracks of the watched
	channel, in the unique database, with database clocks. If it doesn't start, the previous track collection remains."""
	global _culegator
	if _culegator is None:
		try:
			from Components import HdsCulegereCanale
			_culegator = HdsCulegereCanale.porneste(session)
		except Exception as e:
			_jurnal('culegerea unita nu a pornit: %s' % e)
			try:
				_culegator = P.Culegator(session.nav)
			except Exception as e2:
				_jurnal('culegerea pistelor nu a pornit: %s' % e2)


def index_cu_piste(fortat=False):
	"""Search index with measurements and database tracks (same for screen and web page), done on the spot,
	on the calling thread (for callers who want it immediately, e.g., Channels page; screen and /search use
	cere_index / index_pentru_web)."""
	b = P.baza()
	return X.incarca(X.DIRECTOR, _pozitii_feed(), masurari_curente(), fortat, piste=b.trasaturi(),
		versiune_piste=b.versiune, limba_receptor=P.limba_receptor(), nume_limba=P.nume_limba)


# ---------------------------------------------------------------- background index preparation

def index_la_zi():
	"""Index from memory, if up to date with files, measurements and tracks; otherwise None. A few os.stat
	and two versions, so it can be called at every search opening and every web request."""
	index = X.din_memorie(X.semnatura(X.DIRECTOR, _pozitii_feed()))
	if index is None:
		return None
	b = P.baza()
	if not index.la_zi(masurari_curente(), b.versiune, P.limba_receptor()):
		return None
	return index


class _Pregatire(object):
	"""A new index: reading lamedb and bouquets and Index(...) on a thread (HdsIndexCanale.build, only new files and
	objects); then, on the enigma2 thread, measurements and tracks (looks over the unique database, read only from
	here) in slices of at most FELIE_S (Index.aplica_treptat). At the end, the index enters memory and goes to listeners.
	The old index in memory is not touched while the new one is being prepared. The thread pauses (HdsIndexCanale.Rhythm)
	including when a listener or the /search page waits for it."""

	def __init__(self, fir=None, ceas=None):
		self.ascultatori = []
		# 0.7.7 (EPG3): a request from the /search page (index_pentru_web) that found preparation in progress; like a screen
		# waiting; thread pauses remain active (HdsIndexCanale.Rhythm)
		self.grabita = False
		self.gata = False
		self._rez = {}
		self._lucru = None
		self._pozitii = _pozitii_feed()
		self._separat = fir is None and __import__('os').name == 'posix'
		self._limba = P.limba_receptor()
		try:
			from Components.Language import language
			self._locale = language.getLanguage()
		except ImportError:
			self._locale = None
		self._fotografie = None
		self._marcaje = None
		if self._separat:
			B = X._modul_baza()
			baza = B.baza_existenta() if B is not None else None
			if baza is not None and baza._incarcat:
				t_captura = _timp()
				self._fotografie = baza._c.copy()
				self._rez['captura_ms'] = (_timp() - t_captura) * 1000
				m, b = masurari_curente(), P.baza()
				self._marcaje = (m, m.versiune, b.versiune, P.limba_receptor())
		self._ceas = (ceas or eTimer)()
		self._ceas.callback.append(self._tic)
		t0 = _timp()
		self._inceput = t0
		self._fir = fir or _fir_implicit
		try:
			self._fir(self._construieste)
		except (RuntimeError, MemoryError) as e:
			# LOT2212A: no resources for a thread: the same end as for an index that could not be made.
			self._rez.update(eroare=e, gata=True)
		self._ceas.start(40, False)

	def _construieste(self):
		# Even signature verification can wait for the disk; no bouquet stat on the interface.
		try:
			if X.din_memorie() is not None:
				sem = X.semnatura(X.DIRECTOR, self._pozitii)
				index = X.din_memorie(sem)
				if index is not None:
					self._rez.update(candidat=(sem, index), gata=True)
					return
		except Exception as e:
			self._rez.update(eroare=e, gata=True)
			return
		self._construiesteComplet()

	def _construiesteComplet(self):
		# on thread: nothing from enigma2, nothing common. 0.7.7 (EPG3): with pauses (HdsIndexCanale.Rhythm), so the enigma2 thread
		# doesn't wait for the Python lock while the index is made after boot (INCALZIRE_MS)
		try:
			if self._separat:
				self._rez['index'] = X.index_din_proces(X.DIRECTOR, self._pozitii,
					self._limba, self._fotografie, self._locale)
				self._rez.update(disc=True, gata=True)
				return
			ritm = X.Ritm(cu_pauze=self._cu_pauze, dormi=_dormi)
			self._rez["index"] = X.construieste(X.DIRECTOR, self._pozitii, complet=False, ritm=ritm)
			self._rez["pauze"] = ritm.pauze
		except Exception as e:
			self._rez["eroare"] = e
		self._rez["gata"] = True

	def _cu_pauze(self):
		"""The thread yields even when the list or web page waits for the result."""
		return True

	def _tic(self):
		from Tools.HdsRaspunsTaste import cedeaza_interfata, limita_s
		if cedeaza_interfata(self._ceas, fundal=True):
			return
		try:
			if self._lucru is None:
				if not self._rez.get("gata"):
					self._ceas.start(ASTEPTARE_MS, True)
					return
				if "eroare" in self._rez:
					raise self._rez["eroare"]
				candidat = self._rez.get("candidat")
				if candidat is not None:
					self.sem, self.index = candidat
					b = P.baza()
					if self.index.la_zi(masurari_curente(), b.versiune, P.limba_receptor()):
						self._rez["reutilizat"] = True
						self._sfarsit(self.index)
						return
					self._rez = {}
					self._fir(self._construiesteComplet)
					return
				self.sem, self.index = self._rez["index"]
				if self._rez.get('disc'):
					self.index.nume_limba = P.nume_limba
					if self._marcaje is not None:
						m, v, p, limba = self._marcaje
						self.index.masurari_marcaj = (m, v)
						self.index.piste_aplicate = (p, None, limba)
					self._sfarsit(self.index)
					return
				b = P.baza()
				self._lucru = self.index.aplica_treptat(masurari_curente(), b.trasaturi(), b.versiune,
					P.limba_receptor(), P.nume_limba, pas=min(PAS_FELIE, X.PAS_TREPTAT))
				# 0.7.5 (PRN): slices a few ms apart, each started only AFTER the previous one finished (single-beat
				# clock, started again below). A clock repeated by 4 ms with slices of 12 ms always lagged behind
				# (lib/base/ebase.cpp, eTimer::activate: nextActivation += interval), and the enigma2 loop called it
				# again and again without reading keys: with 39120 channels, 6,5 s without remote control at
				# 82 s after boot, measured by HdsPaznic point 10. Now between slices the loop takes keys and draws.
				self._ceas.stop()
			# at least one piece per beat, then as much as fits in FELIE_S; while the worker is still working (ASTEPTARE_INDEX),
			# the loop sleeps ASTEPTARE_MS instead of spinning (PRF0112C)
			capat = _timp() + limita_s(FELIE_S, .006)
			while True:
				if next(self._lucru) is X.ASTEPTARE_INDEX:
					self._ceas.start(ASTEPTARE_MS, True)
					return
				if _timp() >= capat:
					break
			self._ceas.start(4, True)
		except StopIteration:
			self._sfarsit(self.index)
		except Exception as e:
			_jurnal('pregatirea indexului: %s' % e)
			self._sfarsit(None)

	def _sfarsit(self, index):
		self._ceas.stop()
		self.gata = True
		if _pregatire[0] is self:
			_pregatire[0] = None
		if index is not None and not X.pune_in_memorie(self.sem, index):
			index = self.index = None
		if index is not None:
			if self._rez.get('disc'):
				_jurnal('disc: captura GUI %.2f ms; bloc incarcat maxim %.2f ms' % (
					self._rez.get('captura_ms', 0), getattr(index, '_disc_bloc_max_ms', 0)))
			if not self._rez.get("reutilizat"):
				_jurnal('index: %d canale pregatite in %.0f ms (piste stiute la %d; pauzele firului %.0f ms)' % (
					len(index.canale), (_timp() - self._inceput) * 1000,
					index._disc_piste if hasattr(index, "_disc_piste") else index.canale_cu_piste(),
					self._rez.get("pauze", 0.0) * 1000))
		ascultatori, self.ascultatori = self.ascultatori, []
		for f in ascultatori:
			try:
				f(index)
			except Exception as e:
				_jurnal('dupa pregatirea indexului: %s' % e)


_pregatire = [None]
_ceasIncalzire = []


def _timp():
	# 0.7.5 (PRN): monotonic clock; wall clock jumps to NTP (SF8008 has no battery clock) and a slice stretched over a
	# jump back would hold the main thread until the whole index finishes
	import time
	return time.monotonic()


def _dormi(secunde):
	# index thread pauses (HdsIndexCanale.Rhythm); replaced in tests
	import time
	time.sleep(secunde)


def _fir_implicit(functie):
	import _thread
	return _thread.start_new_thread(functie, ())


def porneste_pregatirea(la_gata=None):
	"""Prepares a new index in the background (only one preparation at a time; requests coming in between wait for the
	same one). la_gata(index or None) is called on the enigma2 thread."""
	lucrare = _pregatire[0]
	if lucrare is None:
		lucrare = _pregatire[0] = _Pregatire()
	if la_gata is not None:
		lucrare.ascultatori.append(la_gata)
	return lucrare


def nu_mai_astepta(la_gata):
	lucrare = _pregatire[0]
	if lucrare is not None and la_gata in lucrare.ascultatori:
		lucrare.ascultatori.remove(la_gata)


def cere_index(la_gata):
	"""Up-to-date index for the screen: files are checked in the background, la_gata(index) comes to the interface after
	verification (or on the spot with IN_FUNDAL = False). -> old index from memory, to be used
	until then, or None (none yet: "Preparing channel list...")."""
	if not IN_FUNDAL:
		index = index_cu_piste()
		la_gata(index)
		return index
	porneste_pregatirea(la_gata)
	return X.din_memorie()


def index_pentru_web():
	"""Index for /search page: the one in memory, on the spot (up to date or old, and the old one starts preparation
	of a new one); None while none exists yet (page asks again shortly)."""
	if not IN_FUNDAL:
		return index_cu_piste()
	porneste_pregatirea().grabita = True
	return X.din_memorie()


def _incalzeste():
	# Keep explicit TV and web requests on the usual asynchronous path.
	from Tools.HdsRam import mic
	if not IN_FUNDAL or _ceasIncalzire or mic():
		return
	try:
		ceas = eTimer()
		def dupa_prima_interfata():
			# The clock can arrive while the first bar is still building.
			# Explicit search requests remain available in the meantime.
			from Components.HdsDateFundal import dupaPornire
			dupaPornire(porneste_pregatirea, 'index canale')
		ceas.callback.append(dupa_prima_interfata)
		ceas.start(INCALZIRE_MS, True)
		_ceasIncalzire.append(ceas)
	except Exception as e:
		_jurnal('pregatirea indexului dupa pornire: %s' % e)


def canale_de_citit(canale):
	"""Only DVB channels (from lamedb): streams have no PMT to read."""
	return [c for c in canale if P.transponder_din_ref(c.ref) is not None]


def fara_piste(c):
	"""Channel has no record in the tracks database (a channel read without any track is no longer "without tracks")."""
	return not c.stiut


def _protejat(ref):
	"""Is the channel under parental control? Then "Update" does not start it (Components/ParentalControl.py 143)."""
	try:
		from Components.config import config
		pc = config.ParentalControl
		if not (pc.configured.value and pc.servicepinactive.value):
			return False
	except Exception:
		return False
	try:
		from Components.ParentalControl import parentalControl
		from enigma import eServiceReference
		return parentalControl.getProtectionLevel(eServiceReference(ref).toCompareString()) != -1
	except Exception:
		return True


def _inregistrari(session):
	try:
		return bool(session.nav.getRecordings())
	except Exception:
		return False


# update in progress (only one) and last status, for the web page
_actualizare = {'ecran': None, 'ultima': None}


def stare_actualizare():
	ecran = _actualizare['ecran']
	if ecran is not None and ecran.actualizare is not None:
		return ecran.actualizare.stare()
	return _actualizare['ultima']


def opreste_actualizare():
	ecran = _actualizare['ecran']
	if ecran is not None:
		ecran.keyOpreste()
		return True
	return False


def sari_pozitia_actualizare():
	""""Skip this satellite" (YELLOW key on TV, button in /search). -> text of the skipped position, or
	None (no pass in progress)."""
	ecran = _actualizare['ecran']
	if ecran is not None:
		return ecran.keySari()
	return None


def text_ramas(secunde):
	""""takes about N more minutes", based on measured times; under a minute, "less than a minute left"."""
	if secunde < 60:
		return _('mai e mai puțin de un minut')
	minute = (int(secunde) + 30) // 60
	return ngettext('mai durează cam %d minut', 'mai durează cam %d minute', minute) % minute


def porneste_actualizare(session, grupuri, motor=None, la_gata=None, facute=None, inainte=0, neprinse=None, lasate=None):
	"""Starts transponder pass, with progress screen on TV. -> None, or text for the human when not possible (already
	running, a recording holds the tuner, nothing to read). done / before: resuming a stopped pass (P.resume):
	transponder keys finished then and how many are in the current plan. uncaptured: positions without signal
	never attempted at human request; skipped: those removed from the plan (Components/HdsIstoricSemnal.py)."""
	if _actualizare['ecran'] is not None:
		return _('Actualizarea pistelor merge deja.')
	if not grupuri:
		return _('Niciun canal de satelit, cablu sau terestru de citit.')
	if _inregistrari(session):
		return _('În timpul unei înregistrări nu se poate: tunerul e ocupat.')
	if motor is None:
		motor = P.are_motor()
	kw = {'facute': facute, 'inainte': inainte} if facute else {}
	if neprinse:
		kw['neprinse'] = neprinse
	if lasate:
		kw['lasate'] = lasate
	if la_gata is None:
		session.open(HdsActualizarePiste, grupuri, motor, **kw)
	else:
		session.openWithCallback(la_gata, HdsActualizarePiste, grupuri, motor, **kw)
	return None


_ceasuriDupaScanare = []
_ultimaScanarePiste = None
INTREBARE_DUPA_SCANARE_S = 30     # no response: "No" (e.g., scan started from web, with no one at the TV)


def noteaza_dupa_scanare(scanat):
	"""Offer from result and web remains limited to the finished scan."""
	global _ultimaScanarePiste
	_ultimaScanarePiste = scanat
	_noteazaScanarea(scanat)


def canale_ultima_scanare(index):
	if _ultimaScanarePiste is None:
		return []
	return canale_dupa_scanare(index, _ultimaScanarePiste)


def intreaba_dupa_scanare(session, intarziere_ms=500, scanat=None):
	"""Called on explicit choice of reading tracks from scan result. Does nothing on the spot: scan screen
	closes without waiting. After `intarziere_ms`, when the stack of screens has settled, the index is read again (lamedb
	was just written) and, if there are channels without known tracks, the human is asked if they want to read them
	now, with the same pass as "Update". Any error remains here (log), does not reach the scan. scanned:
	what passed through the scan (Components/ServiceScan.hdsCeAScanat): the question includes only channels from
	there (canale_dupa_scanare); None = whole index."""
	try:
		ceas = eTimer()
		_ceasuriDupaScanare.append(ceas)

		def acum():
			if ceas in _ceasuriDupaScanare:
				_ceasuriDupaScanare.remove(ceas)
			try:
				_intreabaDupaScanare(session, scanat)
			except Exception as e:
				_jurnal('dupa scanare: %s' % e)
		ceas.callback.append(acum)
		ceas.start(intarziere_ms, True)
	except Exception as e:
		_jurnal('dupa scanare: %s' % e)


def _noteazaScanarea(scanat):
	"""Transponders that gave tables in the scan had signal: enter signal history
	(Components/HdsIstoricSemnal.py; quality is not known here)."""
	transpondere = (scanat or {}).get('transpondere')
	if not transpondere:
		return
	try:
		from Components import HdsIstoricSemnal as I
		ist = I.istoric()
		for ns, tsid, onid in transpondere:
			ist.noteaza(ns, tsid, onid)
		# one full scan = one write (only when it brought something new compared to what was written)
		if ist.nou:
			ist.salveaza()
	except Exception as e:
		_jurnal('istoricul semnalului dupa scanare: %s' % e)


def _intreabaDupaScanare(session, scanat=None):
	_noteazaScanarea(scanat)
	if _actualizare['ecran'] is not None or _inregistrari(session):
		return
	# lamedb was just written: new index is prepared in the background (1-2 s on receiver), then the question
	cere_index(lambda index: index is not None and _intreabaDupaScanareCu(session, index, scanat))


def din_scanare(c, scanat):
	"""Did the channel pass through the `scanat` scan? Its position (from index: orbital position, "cable", "terrestrial") is
	among the scan positions and, when the kernel gave the scanned transponders, its transponder (namespace, tsid, onid) is
	one of them. scanned None: any channel."""
	if scanat is None:
		return True
	pozitii = scanat.get('pozitii')
	if pozitii is not None and getattr(c, 'poz', None) not in pozitii:
		return False
	transpondere = scanat.get('transpondere')
	if transpondere is not None:
		tp = P.transponder_din_ref(getattr(c, 'ref', ''))
		if tp is None or (tp[1] & 0xFFFFFFFF, tp[2], tp[3]) not in transpondere:
			return False
	return True


def canale_dupa_scanare(index, scanat=None):
	"""DVB channels without known tracks that passed through the `scanat` scan (for the question after the scan)."""
	return [c for c in canale_de_citit(index.canale) if fara_piste(c) and din_scanare(c, scanat)]


def are_motor_pentru(grupuri):
	"""Motorized antenna matters only when the pass also has satellite channels (cable and terrestrial do not move it)."""
	return any(isinstance(g.poz, int) for g in grupuri) and P.are_motor()


def _intreabaDupaScanareCu(session, index, scanat=None):
	if _actualizare['ecran'] is not None or _inregistrari(session):
		return
	canale = canale_dupa_scanare(index, scanat)
	grupuri = P.transpondere_din_canale(canale)
	if not grupuri:
		return
	motor = are_motor_pentru(grupuri)
	n = len(canale)
	text = ngettext('%d canal nu are încă pistele citite (teletext, subtitrări, limbi, HbbTV).',
		'%d canale nu au încă pistele citite (teletext, subtitrări, limbi, HbbTV).', n) % n + ' ' + \
		P.text_confirmare(grupuri, motor)

	def raspuns(da):
		if da:
			eroare = porneste_actualizare(session, grupuri, motor)
			if eroare:
				session.open(MessageBox, eroare, MessageBox.TYPE_INFO, timeout=8)
	session.openWithCallback(raspuns, MessageBox, text, MessageBox.TYPE_YESNO, timeout=INTREBARE_DUPA_SCANARE_S,
		default=False)


class HdsActualizarePiste(Screen):
	"""Transponder pass progress ("Update tracks"). EXIT stops and returns to the previous channel. Stays at the bottom
	of the screen, over the image; HDSatelit skin doesn't have the screen, so the one here is used."""
	skin = """
	<screen name="HdsActualizarePiste" resolution="1920,1080" position="center,center" size="1100,190" title="Pistele canalelor" flags="wfNoBorder" backgroundColor="#1010162A">
		<widget name="titlu" position="24,12" size="1052,44" font="Regular;30" foregroundColor="#00F2F4F8" backgroundColor="#1010162A" transparent="1" valign="center" noWrap="1" />
		<widget name="stare" position="24,60" size="1052,40" font="Regular;26" foregroundColor="#00F5B83D" backgroundColor="#1010162A" transparent="1" valign="center" noWrap="1" />
		<widget name="detalii" position="24,104" size="1052,36" font="Regular;22" foregroundColor="#00C9D2E3" backgroundColor="#1010162A" transparent="1" valign="center" noWrap="1" />
		<widget name="indiciu" position="24,146" size="1052,32" font="Regular;20" foregroundColor="#00AEB9CC" backgroundColor="#1010162A" transparent="1" valign="center" noWrap="1" />
	</screen>"""

	def __init__(self, session, grupuri, motor=False, facute=None, inainte=0, neprinse=None, lasate=None):
		Screen.__init__(self, session)
		self.setTitle(_('Pistele canalelor'))
		self.grupuri = grupuri
		self.motor = motor
		self.facute = facute
		self.inainte = inainte
		self.neprinse = neprinse
		self.lasate = lasate
		self.actualizare = None
		self['titlu'] = Label(_('Se citesc pistele canalelor'))
		self['stare'] = Label('')
		self['detalii'] = Label('')
		self['indiciu'] = Label(_('EXIT oprește și revine la canalul de dinainte'))
		self['actiuni'] = ActionMap(['OkCancelActions', 'ColorActions'], {'cancel': self.keyOpreste, 'ok': self._nimic,
			'yellow': self.keySari}, -1)
		# start after the screen is visible (not from onLayoutFinish: a pass with nothing to do would close there)
		self.ceasPornire = eTimer()
		self.ceasPornire.callback.append(self._porneste)
		self.onLayoutFinish.append(self._laLayout)
		_actualizare['ecran'] = self

	def _nimic(self):
		pass

	def _laLayout(self):
		try:
			from enigma import ePoint
			d = getDesktop(0).size()
			s = self.instance.size()
			self.instance.move(ePoint((d.width() - s.width()) // 2, d.height() - s.height() - int(60 * _factor())))
		except Exception:
			pass
		self.ceasPornire.start(200, True)

	def _porneste(self):
		if _culegator is not None:
			_culegator.opreste_pentru(True)
		self.actualizare = P.Actualizare(self.session.nav, self.grupuri, motor=self.motor, protejat=_protejat,
			la_pas=self._pas, la_sfarsit=self._sfarsit, facute=self.facute, inainte=self.inainte, neprinse=self.neprinse,
			lasate=self.lasate)
		_jurnal('actualizarea pistelor: %d transpondere, motor %s, reluata dupa %d' % (len(self.grupuri), self.motor,
			self.inainte if self.facute else 0))
		self.actualizare.porneste()

	def _pas(self, stare):
		text = _('Transponderul %d din %d') % (stare['pas'], stare['total'])
		if stare.get('rotire') and stare['pozitie']:
			# only when the kernel says the motor is running (P.Update.status); signal is expected only after, so it's not
			# a block
			text += ' · ' + _('Antena se rotește spre %s') % stare['pozitie']
		elif stare.get('astept_semnal'):
			# after move command, without proof that the motor is running, while the tuner hasn't caught a signal yet: only what is
			# known for sure, frequency and seconds remaining until the next transponder
			text += (' · ' + stare['pozitie'] if stare['pozitie'] else '') + ' · ' + P.text_asteptare_semnal(stare)
		else:
			text += (' · ' + stare['pozitie'] if stare['pozitie'] else '') + (' · ' + stare['canal'] if stare['canal'] else '')
		self['stare'].setText(text)
		# at zero another phrase: text_numar(0) is "No channel", made for the beginning of a row
		detalii = _('Pistele citite la %s') % X.text_numar(stare['citite']) if stare['citite'] > 0 else 			_('Nicio pistă citită încă')
		if stare.get('ramas_s') is not None and stare.get('activ'):
			detalii += ' · ' + text_ramas(stare['ramas_s'])
		self['detalii'].setText(detalii)
		# YELLOW only when there is something to skip; skipped position is stated until the next step of another position
		indiciu = _('EXIT oprește și revine la canalul de dinainte')
		if stare.get('poate_sari') and stare.get('pozitie'):
			indiciu += ' · ' + (_('GALBEN: sari peste satelitul acesta') if stare.get('satelit') else
				_('GALBEN: sari peste %s') % stare['pozitie'])
		self['indiciu'].setText(indiciu)

	def _sfarsit(self, stare):
		if _culegator is not None:
			_culegator.opreste_pentru(False)
		_actualizare['ultima'] = stare
		_actualizare['ecran'] = None
		_jurnal('actualizarea pistelor gata: %s' % stare)
		self.close(stare)

	def keySari(self):
		"""YELLOW: remaining transponders from the current position are skipped, the pass goes to the next position."""
		if self.actualizare is None:
			return None
		return self.actualizare.sari_pozitia()

	def keyOpreste(self):
		if self.actualizare is not None:
			self.actualizare.opreste()
		else:
			self.ceasPornire.stop()
			self._sfarsit({'activ': False, 'oprit': True, 'pas': 0, 'total': len(self.grupuri), 'canal': '',
				'pozitie': '', 'citite': 0, 'fara_semnal': 0, 'sarite': 0})


def masurari_curente():
	"""Resolution and codec measured, {key: [height, progressive, code]}, from the unique database (view expanded on
	request; same database that the collection writes, so what was measured now is seen immediately)."""
	return X.masuratori().toate()


def _curata_id(feed_id):
	return ''.join(ch for ch in str(feed_id) if ch.isalnum() or ch in '_-.')[:64]


# DAB+ / DVB-T2 bouquets and the sign (relay address) showing that the bouquet has at least one station
_BUCHETE_FEED = (('dab', 'userbouquet.hds_dab.radio', b'/dab/'), ('t2', 'userbouquet.hds_t2.tv', b'/t2/'))
# result of the last read, kept after bouquet signature (mtime, size): lists (tens of KB of JSON) are no longer read
# on the enigma2 thread at every index_la_zi
_POZITII = {'semn': None, 'rez': {}}


def _semn_buchete():
	import os
	semn = []
	for tip, buchet, _prefix in _BUCHETE_FEED:
		try:
			st = os.stat(os.path.join(X.DIRECTOR, buchet))
			semn.append((tip, st.st_mtime, st.st_size))
		except OSError:
			semn.append((tip, None, None))
	return tuple(semn)


def _buchet_cu_posturi(cale, prefix):
	"""The bouquet has at least one relay entry (a few KB, read only when its signature has changed)."""
	try:
		with open(cale, 'rb') as f:
			return prefix in f.read(262144)
	except (IOError, OSError):
		return False


def _pozitii_feed():
	"""{('dab'|'t2', feed): position} from DAB+ / DVB-T2 lists, only for bouquets that have stations. An empty
	bouquet (set at boot, before the first scan) has no positions to search, so the lists are not read."""
	import os
	semn = _semn_buchete()
	if semn == _POZITII['semn']:
		return _POZITII['rez']
	rez = {}
	for tip, buchet, prefix in _BUCHETE_FEED:
		if not _buchet_cu_posturi(os.path.join(X.DIRECTOR, buchet), prefix):
			continue
		try:
			from Hds.DabT2 import liste
			for tp in liste.incarca(tip).get('transpondere', []):
				poz = tp.get('pozitie')
				if not isinstance(poz, int):
					continue
				for f in tp.get('feeduri', []):
					if f.get('id') is not None:
						rez[(tip, _curata_id(f.get('id')))] = poz
		except Exception as e:
			_jurnal('pozitiile %s: %s' % (tip, e))
	_POZITII['semn'], _POZITII['rez'] = semn, rez
	return rez


# ---------------------------------------------------------------- search memory

# {False: TV list, True: radio list} -> screen state at closing (see HdsCautareCanale._tineMinte), plus "chosen"
# (key of the channel started from results) and "reopen" (set by dupa_zap, consumed by de_redeschis)
_memorie = {}


def cheie_canal(ref):
	"""Comparison key for a text reference: the same for Canal.ref (hex with uppercase letters, from lamedb) and for the
	reference of the started channel (HdsIndexCanale.cheie_din_ref; a reference it does not understand remains as is)."""
	if not ref:
		return None
	return X.cheie_din_ref(ref) or ref


def _cheie(canal):
	return canal.cheie_mas or cheie_canal(canal.ref)


def memoria(radio):
	"""The remembered state of the TV search (radio False) or radio, or None."""
	return _memorie.get(bool(radio))


def uita_cautarea(radio=None):
	"""Clears the memory of a list (or both, radio None)."""
	if radio is None:
		_memorie.clear()
	else:
		_memorie.pop(bool(radio), None)


def _implicita(radio, g, valori):
	# the choice with which the search opens from the radio list (Radio + DAB+ in "Type") is not a user-defined filter
	return radio and g == 'tip' and set(valori) <= X.TIPURI_NUMAI_RADIO


def are_criterii(m, radio=False):
	"""The memory has a searched name or a user-defined filter (otherwise the results are the usual list)."""
	if not m:
		return False
	if m.get('text'):
		return True
	return any(v and not _implicita(radio, g, v) for g, v in m.get('selectie', {}).items())


def dupa_zap(radio, ref):
	"""The channel list started channel `ref`, chosen in its search results: at the next opening of the list, the
	search reopens (de_redeschis), with the cursor on it."""
	m = _memorie.get(bool(radio))
	if m is not None:
		m['redeschide'] = True
		m['ales'] = cheie_canal(ref)


def de_redeschis(radio, ref_curent):
	"""Called at every opening of the channel list. -> True only once after dupa_zap, if the memory has criteria and
	the current channel is still the one started from the results; after P+/P-, digits or guide, the list opens normally,
	where the current channel is (TEXT brings back the remembered search). The flag is cleared anyway, so returning to
	the list after closing the search does not reopen it."""
	m = _memorie.get(bool(radio))
	if not m or not m.get('redeschide'):
		return False
	m['redeschide'] = False
	cheie = cheie_canal(ref_curent)
	return bool(cheie) and cheie == m.get('ales') and are_criterii(m, radio)


# ---------------------------------------------------------------- the screen

class HdsCautareCanale(Screen, HelpableScreen):
	# reserve for a skin without this screen (the HDSatelit skin has it, with font aliases HdsCautare*)
	skin = """
	<screen name="HdsCautareCanale" position="center,center" size="1200,660" title="Căutare canale">
		<widget name="filtre" position="10,10" size="1180,231" itemHeight="33" selectionDisabled="1" scrollbarMode="showNever" transparent="1" zPosition="2" />
		<widget name="indiciu" position="10,246" size="880,30" font="Regular;19" foregroundColor="#00AEB9CC" valign="center" noWrap="1" transparent="1" zPosition="2" />
		<widget name="numar" position="890,246" size="300,30" font="Regular;22" foregroundColor="#00F5B83D" halign="right" valign="center" noWrap="1" transparent="1" zPosition="2" />
		<eLabel position="10,280" size="1180,1" backgroundColor="#00AEB9CC" zPosition="1" />
		<widget name="rezultate" position="10,284" size="1180,333" itemHeight="37" backgroundColorSelected="#00374EA1" foregroundColorSelected="#00FFFFFF" scrollbarMode="showOnDemand" transparent="1" zPosition="2" />
		<widget name="gol" position="10,320" size="1180,80" font="Regular;22" halign="center" valign="center" transparent="1" zPosition="3" />
		<widget name="key_red" position="10,624" size="290,30" font="Regular;19" backgroundColor="#00E5484D" halign="center" valign="center" zPosition="2" />
		<widget name="key_green" position="306,624" size="290,30" font="Regular;19" backgroundColor="#0046B06A" halign="center" valign="center" zPosition="2" />
		<widget name="key_yellow" position="602,624" size="290,30" font="Regular;19" backgroundColor="#00E8B93A" halign="center" valign="center" zPosition="2" />
		<widget name="key_blue" position="898,624" size="292,30" font="Regular;19" backgroundColor="#003D7BE0" halign="center" valign="center" zPosition="2" />
	</screen>"""

	def __init__(self, session, radio=False, refCurent=None, redeschisa=False):
		"""refCurent: reference of the currently started channel (the cursor moves to it if it is among the results); reopened:
		the channel list reopens the search after a channel started from it (focus in the results list)."""
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.setTitle(_(TITLU))

		self.index = None
		self.text = ''
		self.inAsteptare = ''          # SMS letter not yet confirmed (can still be changed with same key)
		self.selectie = dict((g, set()) for g in X.GRUPURI)
		if radio:
			self.selectie['tip'] = set(('radio', 'dab'))
		self.radio = radio
		self.randuri = ['nume']    # "name" and visible groups, in the order of the rows on the screen (left, right)
		self.rand = 0              # focus: group position in self.randuri
		self.asezare = [('nume', None)]   # rows on the screen: (left group, right group or None)
		self.locuri = {'nume': (0, 0)}    # group -> (row on screen, column 0 left / 1 right)
		self.parte = 0             # column entered from "Name" with Down
		self.douaColoane = False
		self.inLista = False
		self.coloana = dict((g, 0) for g in X.GRUPURI)
		self.decalaj = dict((g, 0) for g in X.GRUPURI)
		self.rezultate = []
		# how many channels would remain with each checked option (Index.numara_fatetat), after the chosen filters and searched name;
		# None without filters and without
		# text. The option with 0 is drawn dimmed (as in the Channels and Search web pages, where the number is also visible)
		self.fatete = None
		self.sms = NumericalTextInput(nextFunc=self._literaConfirmata)
		self.sms.mapping = list(LITERE_SMS)
		self.modTastatura = None
		self.peButon = False       # on the "Name" row, focus on the "Update channel tracks" button
		self.ceasText = None       # text search deferred (AMANARE_TEXT_MS)
		self._ceasFiltrare = None
		self._lucruFiltrare = None
		self.inchis = False
		self.reface = False        # after "Update tracks": the index is set again even if it is the same object
		self.intrariFiltre = []    # rows on the screen (see _puneFiltre)
		self._randuriRez = {}      # already built result rows, by channel (see _randRezultat)
		self._generatieRez = None  # the index, measurements and tracks with which they were built
		self.randuriRez = 7        # how many result rows fit in the list in the skin (see _pregateste)
		self.masuraNume = None     # width of the written name (Components/HdsCampText.Masura), set in _pregateste
		self.masuraTitlu = None    # width of the window title, with its font from the skin (see _incapeTitlu)
		self.latimeTitlu = 0
		self.randuriVazute = 7     # how many filter rows fit in the list in the skin (see _paginaFiltre)
		self._pagina = None        # (list on screen, its page), see _paginaFiltre
		self._afisat = {}          # what is already on screen (texts, visible empty, list selection), see _pune
		self._focusDorit = None    # the group with focus from memory, set at the first index (_randuriDinIndex)
		# channel keys on which the cursor is placed at the first index, in order (current channel, the one under the cursor at
		# closing); they are cleared when one has been found (_puneIndex)
		self.tinte = (cheie_canal(refCurent),) if refCurent else ()
		self._dinMemorie(redeschisa)

		self['filtre'] = MenuList(self.intrariFiltre, content=eListboxPythonMultiContent)
		self['rezultate'] = MenuList([], content=eListboxPythonMultiContent)
		self['numar'] = Label('')
		self['indiciu'] = Label('')
		self['gol'] = Label('')
		self['key_red'] = Button(_('Șterge filtrele'))
		self['key_green'] = Button(_('Tastatură'))
		self['key_yellow'] = Button(_('Șterge litera'))
		self['key_blue'] = Button(_('La listă'))

		# help texts (HELP key) are short: image help list cuts long rows
		self['actiuni'] = HelpableActionMap(self, 'OkCancelActions', {
			'ok': (self.keyOk, _('Pornește filtrul sau canalul')),
			'cancel': (self.keyCancel, _('Înapoi la lista de canale')),
		}, -1)
		self['directii'] = HelpableActionMap(self, 'DirectionActions', {
			'up': (self.keyUp, _('Rândul de sus')),
			'down': (self.keyDown, _('Rândul de jos')),
			'left': (self.keyLeft, _('Opțiunea din stânga')),
			'right': (self.keyRight, _('Opțiunea din dreapta')),
			'upRepeated': self.keyUp,
			'downRepeated': self.keyDown,
			# held down, the arrow scrolls through the row options, but does not jump to the other column
			'leftRepeated': self.keyLeftRepetat,
			'rightRepeated': self.keyRightRepetat,
			# key release: nothing to do, but bound, so log doesn't write "unknown action"
			'upUp': self._nimic,
			'downUp': self._nimic,
			'leftUp': self._nimic,
			'rightUp': self._nimic,
		}, -1)
		self['culori'] = HelpableActionMap(self, 'ColorActions', {
			'red': (self.keyRosu, _('Șterge filtrele și numele')),
			'green': (self.keyTastatura, _('Tastatura de pe ecran')),
			'yellow': (self.keyStergeLitera, _('Șterge ultima literă')),
			'blue': (self.keyAlbastru, _('Filtrele sau lista de canale')),
		}, -1)
		cifre = dict((str(i), boundFunction(self.keyCifra, i)) for i in range(10))
		cifre['2'] = (boundFunction(self.keyCifra, 2), _('Numele, cu tastele 0-9'))
		self['cifre'] = HelpableActionMap(self, 'NumberActions', cifre, -1)
		self['text'] = HelpableActionMap(self, 'HdsCautareActions', {
			'cautare': (self.keyTastatura, _('Tastatura de pe ecran')),
		}, -1)
		self['ascii'] = ActionMap(['InputAsciiActions'], {'gotAsciiCode': self.keyAscii}, -1)
		# Backspace from a USB keyboard deletes last letter (data/keymap.xml; console doesn't send its character)
		self['sterge'] = ActionMap(['HdsTastaturaStergeActions'], {'deleteBackward': self.keyStergeLitera}, -1)
		self['meniu'] = HelpableActionMap(self, 'MenuActions', {
			'menu': (self.keyMeniu, _('Actualizează pistele canalelor')),
		}, -1)

		self.onLayoutFinish.append(self._pregateste)
		self.onExecBegin.append(self._modAscii)
		self.onClose.append(self._laInchidere)

	# ------------------------------------------------------------ memory

	def _dinMemorie(self, redeschisa):
		"""State from the previous closing (text, filters, columns, focus); filters that no longer exist in the index are
		removed at the first index (_randuriDinIndex). Reopened after a channel started from results: focus in the
		list, cursor on the started channel."""
		m = _memorie.get(bool(self.radio))
		if m is None:
			return
		self.text = m['text']
		for g in X.GRUPURI:
			self.selectie[g] = set(m['selectie'].get(g, ()))
		self.coloana.update(m['coloana'])
		self.decalaj.update(m['decalaj'])
		self.parte = m['parte']
		self._focusDorit = m['focus']
		self.inLista = bool(m['inLista'] or redeschisa)
		self.tinte = tuple(k for k in self.tinte + ((m.get('ales'),) if redeschisa else ()) + (m.get('cursor'),) if k)

	def _tineMinte(self):
		"""Current state in the list memory (at closing, and when it closes with a chosen channel). Without a name and without
		user-defined filters, the memory is cleared: the next opening is a new search (in the radio list with Radio + DAB+
		chosen, as before), not one with "Type" cleared of red."""
		vechi = _memorie.get(bool(self.radio)) or {}
		cur = self['rezultate'].getCurrent() if self.rezultate else None
		m = {
			'text': self.text,
			'selectie': dict((g, set(v)) for g, v in self.selectie.items()),
			'coloana': dict(self.coloana),
			'decalaj': dict(self.decalaj),
			'parte': self.parte,
			'focus': self._focusDorit or (self.randuri[self.rand] if 0 <= self.rand < len(self.randuri) else 'nume'),
			'inLista': self.inLista,
			'cursor': _cheie(cur[0]) if cur else vechi.get('cursor'),
			'ales': vechi.get('ales'),
			'redeschide': False,
		}
		if are_criterii(m, self.radio):
			_memorie[bool(self.radio)] = m
		else:
			_memorie.pop(bool(self.radio), None)

	def _laTinta(self, chei):
		"""List cursor on the first channel found among the keys, in their order. -> True if it found it."""
		if not self.rezultate:
			return False
		memo = getattr(self, '_pozitiiRezultate', None)
		if memo is not None and memo[0] is self.rezultate:
			pozitii = memo[1]
		else:
			pozitii = {}
			for i, c in enumerate(self.rezultate):
				pozitii.setdefault(_cheie(c), i)
		for k in chei:
			if k in pozitii:
				self['rezultate'].moveToIndex(pozitii[k])
				return True
		return False

	# ------------------------------------------------------------ preparation

	def _pregateste(self):
		fontRand, self.marimeRand, self.inaltimeRand = _font('HdsCautareRand', 'Regular', 28, 50)
		fontNume, _m, self.inaltimeRez = _font('HdsCautareNume', 'Regular', 32, 56)
		fontMic, _m, _h = _font('HdsCautareMic', 'Regular', 25, 56)
		f = self['filtre']
		f.l.setFont(0, fontRand)
		f.l.setItemHeight(self.inaltimeRand)
		f.selectionEnabled(False)
		# width of the written name, in the row font ("Name" box: when it no longer fits, its tail is visible)
		self.masuraNume = Masura(getattr(self, 'instance', None), fontRand)
		# actual width of the window title, with the font of the title label in the skin (_incapeTitlu)
		eticheta = self._etichetaTitlului()
		if eticheta is not None:
			try:
				self.latimeTitlu = eticheta.size().width()
				self.masuraTitlu = Masura(getattr(self, 'instance', None), eticheta.getFont())
			except Exception as e:
				_jurnal('titlul: %s' % e)
		r = self['rezultate']
		r.l.setFont(0, fontNume)
		r.l.setFont(1, fontMic)
		r.l.setItemHeight(self.inaltimeRez)
		r.l.setBuildFunc(self._randRezultat)
		self._randuriIntregi(f, self.inaltimeRand)
		self._randuriIntregi(r, self.inaltimeRez)
		try:
			self.latimeFiltre = f.instance.size().width()
			self.latimeRez = r.instance.size().width()
			self.randuriVazute = max(1, f.instance.size().height() // max(1, self.inaltimeRand))
			self.randuriRez = max(1, r.instance.size().height() // max(1, self.inaltimeRez))
		except Exception:
			self.latimeFiltre = self.latimeRez = int(1712 * _factor())
		self.douaColoane = self.latimeFiltre >= int(LATIME_DOUA_COLOANE * _factor())
		# row labels with a smaller font (space for options in two columns), alias HdsCautareEticheta
		fontEticheta, self.marimeEticheta, _h = _font('HdsCautareEticheta', 'Regular', 24, self.inaltimeRand)
		f.l.setFont(1, fontEticheta)
		self.c = dict((k, _culoare(k)) for k in CULORI)
		self._coloaneRez()
		# text of the top boxes, not centered by letter outline (otherwise "HD 720p" sits higher than "SD"): a y
		# calculated once from the font size
		self.susOptiune = max(0, (self.inaltimeRand - 2 * max(4, self.inaltimeRand // 10) - int(self.marimeRand * 1.2)) // 2)
		self.susEticheta = max(0, (self.inaltimeRand - int(self.marimeEticheta * 1.2)) // 2)
		self.index = None
		try:
			vechi = cere_index(self._indexGata)
		except Exception as e:
			_jurnal('nu am putut citi lista de canale: %s' % e)
			vechi = X.Index([])
		if self.index is None:
			if vechi is not None:
				# index from memory, slightly old (new measurements or tracks): in place; the new one replaces it
				self._puneIndex(vechi)
			else:
				self._arataPregatire()

	@staticmethod
	def _randuriIntregi(lista, inaltime):
		"""With enlarged text (the row grows by the percentage, _font), the list in the skin no longer has an integer number
		of rows, and the last row was seen cut in half: the list is shortened to full rows. At 100 % nothing changes."""
		try:
			import skin
			if skin.getFontScalePercent() <= 100 or lista.instance is None or inaltime <= 0:
				return
			s = lista.instance.size()
			h = max(inaltime, s.height() // inaltime * inaltime)
			if h != s.height():
				from enigma import eSize
				lista.instance.resize(eSize(s.width(), h))
		except Exception as e:
			_jurnal('randurile intregi: %s' % e)

	def _indexGata(self, index):
		if self.inchis:
			return
		if index is None:
			if self.index is None:
				index = X.Index([])
			else:
				return
		self._puneIndex(index)

	def _puneIndex(self, index):
		"""The Index (first or a newer one): rows and results in it, with filters, text and focus preserved; in the
		results list, the cursor remains on the same channel."""
		if index is self.index and not self.reface:
			return
		self.reface = False
		aleasa = None
		if self.inLista:
			cur = self['rezultate'].getCurrent()
			aleasa = cur and _cheie(cur[0])
		self.index = index
		self._randuriDinIndex()
		self.rezultate = None
		self._filtreaza()
		if IN_FUNDAL:
			self._aleasaDupaFiltrare = aleasa
			return
		# current channel or the one from memory, until it is found once; then the one under the cursor
		if self.tinte and self._laTinta(self.tinte):
			self.tinte = ()
		elif aleasa:
			self._laTinta((aleasa,))

	def _arataPregatire(self):
		"""Before the first index: only the "Name" row and the waiting text."""
		# value other than True / False: the first result (and an empty one) puts its text over the waiting one
		self._afisat['gol'] = 'pregatire'
		self['gol'].setText(_('Se pregătește lista de canale…'))
		self['gol'].show()
		self._deseneazaFiltre()
		self._focusLista()

	def _randuriDinIndex(self):
		"""Rows to show, according to existing options (without image ones when searching only radio); focus remains on
		the same group if it still exists, otherwise on the same row on the screen."""
		vechi = self.randuri[self.rand] if 0 <= self.rand < len(self.randuri) else 'nume'
		if self._focusDorit is not None:
			vechi, self._focusDorit = self._focusDorit, None
		randVechi = self.locuri.get(vechi, (0, 0))[0]
		# a previously chosen option (radio) that does not exist in the list does not remain hidden and active
		for g in X.GRUPURI:
			existente = set(v for v, _e, _n in self.index.optiuni.get(g, ()))
			self.selectie[g] &= existente
		vizibile = self.index.grupuri_vizibile(fara_imagine=X.numai_radio(self.selectie))
		for g in X.GRUPURI:
			if g not in vizibile:
				self.selectie[g] = set()
		self._aseaza(vizibile)
		if vechi in self.randuri:
			self.rand = self.randuri.index(vechi)
		else:
			r = min(randVechi, len(self.asezare) - 1)
			self.rand = self.randuri.index(self._grupPeRand(r, self.parte))

	def _aseaza(self, vizibile):
		"""self.asezare, self.locuri and self.randuri from visible groups: two columns (COLOANA_STANGA / RIGHT) or, on a
		narrow screen, one column (each group on its own row, in the order from GROUPS)."""
		if self.douaColoane:
			stanga = [g for g in COLOANA_STANGA if g in vizibile]
			dreapta = [g for g in COLOANA_DREAPTA if g in vizibile] + \
				[g for g in vizibile if g not in COLOANA_STANGA and g not in COLOANA_DREAPTA]
		else:
			stanga, dreapta = list(vizibile), []
		asezare = [('nume', None)]
		for k in range(max(len(stanga), len(dreapta))):
			asezare.append((stanga[k] if k < len(stanga) else None, dreapta[k] if k < len(dreapta) else None))
		self.asezare = asezare
		self.locuri = {}
		self.randuri = []
		for r, (s, d) in enumerate(asezare):
			for parte, g in ((0, s), (1, d)):
				if g is not None:
					self.locuri[g] = (r, parte)
					self.randuri.append(g)

	def _grupPeRand(self, r, parte):
		"""Group in row r on the screen, in the desired column, otherwise the one in the other column."""
		s, d = self.asezare[r]
		if parte == 1 and d is not None:
			return d
		return s if s is not None else d

	def _randCurent(self):
		return self.locuri.get(self.randuri[self.rand], (0, 0))[0]

	def _coloaneRez(self):
		# to the right remain ~48 px for the scrollbar (drawn over the row, not next to it)
		w = self.latimeRez
		f = w / 1712.0
		x = int(16 * f)
		self.colNume = (x, int(660 * f))
		self.colPoz = (int(700 * f), int(160 * f))
		self.colTip = (int(870 * f), int(130 * f))
		self.colRez = (int(1010 * f), int(140 * f))
		self.colCod = (int(1160 * f), int(130 * f))
		self.colAcces = (int(1300 * f), w - int(1300 * f) - int(56 * f))

	def _modAscii(self):
		try:
			rc = eRCInput.getInstance()
			if self.modTastatura is None:
				self.modTastatura = rc.getKeyboardMode()
			rc.setKeyboardMode(rc.kmAscii)
		except Exception:
			pass

	def _laInchidere(self):
		self.inchis = True
		self._anuleazaFiltrare()
		for m in (self.masuraNume, self.masuraTitlu):
			if m is not None:
				m.inchide()
		nu_mai_astepta(self._indexGata)
		if self.ceasText is not None:
			self.ceasText.stop()
		self.sms.nextKey()         # SMS letter still waiting enters the text, then into memory
		try:
			self._tineMinte()
		except Exception as e:
			_jurnal('memoria cautarii: %s' % e)
		try:
			if self.modTastatura is not None:
				eRCInput.getInstance().setKeyboardMode(self.modTastatura)
		except Exception:
			pass

	# ------------------------------------------------------------ filtering and drawing

	def _textCautat(self):
		return self.text + self.inAsteptare

	def _pune(self, cheie, valoare, fa):
		"""Changes something on the screen only if it differs from what is already there. The core also ignores unchanged text
		or visibility (elabel.cpp 139, ewidget.cpp 105 and 146, elistbox.cpp 396, ewindow.cpp 44); the guard here keeps
		track in Python, and the test counts the calls."""
		if self._afisat.get(cheie, _NIMIC) != valoare:
			self._afisat[cheie] = valoare
			fa(valoare)

	def _filtreaza(self):
		if self.index is None:
			return
		if IN_FUNDAL:
			self._anuleazaFiltrare()
			self._lucruFiltrare = self.index.cauta_treptat(self._textCautat(), self.selectie)
			if self._ceasFiltrare is None:
				self._ceasFiltrare = eTimer()
				self._ceasFiltrare.callback.append(self._ticFiltrare)
			self._ceasFiltrare.start(1, True)
			self._titlu()
			self._deseneazaFiltre()
			return
		self._aplicaFiltrare(self.index.filtreaza(self._textCautat(), self.selectie), self._fatete())

	def _anuleazaFiltrare(self):
		self._lucruFiltrare = None
		self._aleasaDupaFiltrare = None
		ceas = getattr(self, '_ceasFiltrare', None)
		if ceas is not None:
			ceas.stop()

	def _ticFiltrare(self):
		if self.inchis or self._lucruFiltrare is None:
			return
		capat = _timp() + .002
		try:
			while True:
				next(self._lucruFiltrare)
				if _timp() >= capat:
					break
			self._ceasFiltrare.start(4, True)
		except StopIteration as gata:
			self._lucruFiltrare = None
			rez, fatete, randuri, pozitii = gata.value
			aleasa = getattr(self, '_aleasaDupaFiltrare', None)
			if aleasa is not None and self.inLista:
				cur = self['rezultate'].getCurrent()
				if cur:
					aleasa = _cheie(cur[0])
			self._aplicaFiltrare(rez, fatete, randuri)
			self._pozitiiRezultate = (self.rezultate, pozitii)
			if self.tinte and self._laTinta(self.tinte):
				self.tinte = ()
			elif aleasa:
				self._laTinta((aleasa,))
			self._aleasaDupaFiltrare = None
		except Exception as e:
			self._lucruFiltrare = None
			_jurnal('cautarea in felii: %s' % e)

	def _aplicaFiltrare(self, rezultate, fatete, randuri=None):
		# same channels (e.g., an SMS letter still waiting that changes nothing): the list remains on screen
		# untouched, with the cursor where it was; otherwise setList redraws it all (see _puneFiltre)
		if rezultate != self.rezultate:
			self.rezultate = rezultate
			# rows of the first page are built now, not during drawing (see _randRezultat)
			self._pregatesteRanduri(0, self.randuriRez + 1)
			self['rezultate'].setList(randuri if randuri is not None else [(c,) for c in rezultate])
			if rezultate:
				self['rezultate'].moveToIndex(0)
		self._pune('numar', X.text_numar(len(self.rezultate)), self['numar'].setText)
		self._arataGol(not self.rezultate)
		if self.inLista and not self.rezultate:
			self.inLista = False
		self.fatete = fatete
		self._titlu()
		self._deseneazaFiltre()
		self._focusLista()

	def _fatete(self):
		""""Faceted" count of options with chosen filters (Components/HdsIndexCanale.Index.numara_fatetat):
		option X in row G = channels that have X and pass all other chosen rows; None without filters."""
		text = self._textCautat()
		q = X.normalizeaza(text)
		if self.index is None or (not any(self.selectie.values()) and not q):
			return None
		# numbers also take into account the searched name: only channels that match it are counted (a list smaller than the
		# whole index); _filtreaza, which requests them, comes at most once in AMANARE_TEXT_MS while writing
		cheie = (id(self.index), self.index.masurari_marcaj[1], self.index.piste_aplicate, q,
			tuple(sorted((g, tuple(sorted(map(str, v)))) for g, v in self.selectie.items() if v)))
		vechi = getattr(self, '_fateteMemorie', None)
		if vechi is not None and vechi[0] == cheie and vechi[1] is self.index:
			return vechi[2]
		try:
			rez = self.index.numara_fatetat(self.index.canale_pentru_text(text), self.selectie)
		except Exception as e:
			print('[HdsCautareCanale] numerele optiunilor: %s' % e)
			return None
		self._fateteMemorie = (cheie, self.index, rez)
		return rez

	def _optiuneGoala(self, g, v):
		"""With the option checked, no channel would remain (taking into account the other chosen rows)."""
		return self.fatete is not None and self.fatete.get(g, {}).get(v, 1) == 0

	def _filtreazaText(self):
		"""Searched text has changed: "Name" row is redrawn on the spot, search at most once in
		AMANARE_TEXT_MS (a new letter again defers the search that was waiting)."""
		if IN_FUNDAL:
			self._anuleazaFiltrare()
		if self.index is None:
			self._deseneazaFiltre()
			return
		if not AMANARE_TEXT_MS:
			self._filtreaza()
			return
		if self.ceasText is None:
			self.ceasText = eTimer()
			self.ceasText.callback.append(self._filtreaza)
		self.ceasText.start(AMANARE_TEXT_MS, True)
		self._titlu()
		self._deseneazaFiltre()

	def _arataGol(self, gol):
		""""No channel" message: show/hide only when the list goes from empty to full or vice versa."""
		if self._afisat.get('gol') == gol:
			return
		self._afisat['gol'] = gol
		if gol:
			self['gol'].setText(_('Niciun canal nu se potrivește. Roșu șterge filtrele.'))
			self['gol'].show()
		else:
			self['gol'].setText('')
			self['gol'].hide()

	def _titlu(self):
		if self.index is None:
			return
		# full title, with all filters: when it doesn't fit on a row, it scrolls (lib/gui/elabel.h)
		titlu = X.titlu_cautare(_(TITLU), self._textCautat(), self.index.parti_titlu(self.selectie))
		self._pune('titlu', titlu, self.setTitle)

	def _etichetaTitlului(self):
		"""Label in the skin that shows the window title (widget source="Title" render="Label"; the widest one, the others with
		source Title are the colored signs next to the keys), or None (other skin: title in the window frame)."""
		try:
			sursa = self['Title']
		except Exception:
			return None
		bune = []
		for r in getattr(self, 'renderer', None) or ():
			inst = getattr(r, 'instance', None)
			if getattr(r, 'source', None) is sursa and r.__class__.__name__ == 'Label' and inst is not None:
				try:
					bune.append((inst.size().width(), inst))
				except Exception:
					pass
		return max(bune, key=lambda x: x[0])[1] if bune else None

	def _incapeTitlu(self):
		"""(text) -> True when the text fits in the title label (width measured with its font: a title with wide letters, like
		"Â", is cut with "…" before its end, so it doesn't reach next to QUALITY in the Pro theme); None without label to
		measure: then the title is cut after the number of signs (MAX_TITLU), as before."""
		m = self.masuraTitlu
		if m is None or m.eticheta is None or self.latimeTitlu <= 0:
			return None
		latime = self.latimeTitlu

		def incape(text):
			l = m.latime(text)
			return len(text) <= MAX_TITLU if l is None else l <= latime
		return incape

	def _focusLista(self):
		self._pune('selectie', self.inLista, self['rezultate'].selectionEnabled)
		self._pune('albastru', _('La filtre') if self.inLista else _('La listă'), self['key_blue'].setText)
		if self.inLista:
			indiciu = _('OK pornește canalul · Stânga/Dreapta: pagina · Sus la filtre')
		elif self.index is None:
			indiciu = _('0-9 scrii numele, ca la SMS · OK tastatura')
		elif self.randuri[self.rand] == 'nume' and self.peButon:
			indiciu = _('OK alegi canalele ale căror piste se citesc acum · Stânga înapoi la nume')
		elif self.randuri[self.rand] == 'nume':
			indiciu = _('0-9 scrii numele, ca la SMS · OK tastatura · Dreapta: Actualizează pistele · Jos la filtre')
		elif self.randuri[self.rand] == 'msunet':
			# mono / stereo / multichannel: from PMT (at "Update tracks") and from EIT (at viewing)
			n, toate = self.index.cu_optiuni.get('msunet', 0), len(self.index.canale)
			indiciu = X.semnPiste(_('Mono, stereo sau 5.1 se știe la %s din %d · se află privind canalele sau cu Actualizează pistele') %
				(X.text_numar(n), toate))
		elif self.randuri[self.rand] in X.GRUPURI_PISTE:
			cu_piste, toate = self.index.canale_cu_piste(), len(self.index.canale)
			# at zero another phrase: "at no channel", not "at No channel" (text_numar is made for the beginning of a row)
			if cu_piste > 0:
				text = _('Pistele se știu la %s din %d · butonul Actualizează pistele e sus, lângă Nume') % (
					X.text_numar(cu_piste), toate)
			else:
				text = _('Pistele nu se știu încă la niciun canal din %d · butonul Actualizează pistele e sus, lângă Nume') % toate
			indiciu = X.semnPiste(text)
		elif self.douaColoane:
			indiciu = _('Stânga/Dreapta alegi sau treci în cealaltă coloană · OK pornești sau oprești')
		else:
			indiciu = _('Stânga/Dreapta alegi · OK pornești sau oprești · Jos mai departe')
		self._pune('indiciu', indiciu, self['indiciu'].setText)

	def _latimeOptiune(self, text):
		return max(int(self.marimeRand * 3.2), int(len(text) * self.marimeRand * 0.56) + int(self.marimeRand * 1.2))

	def _geometrie(self):
		"""(label x, its width, its font, option x relative to cell start, right column x, line x
		between columns), at list scale (1712 px in the HDSatelit skin)."""
		w = self.latimeFiltre
		f = w / 1712.0
		if self.douaColoane:
			# label of 168 px (15-16 lowercase letters, and in other languages); on the left remain 594 px for options,
			# enough for the widest row (Resolution: SD, HD 720p, Full HD 1080, 4K = 577 px)
			xs = int(w * PARTE_STANGA)
			return int(16 * f), int(168 * f), 1, int(190 * f), xs + int(16 * f), xs + int(7 * f)
		return int(20 * f), int(196 * f), 0, int(228 * f), w, w

	def _deseneazaFiltre(self):
		c = self.c
		h = self.inaltimeRand
		w = self.latimeFiltre
		f = w / 1712.0
		xEticheta, lEticheta, fontEticheta, xOptiuni, xDreapta, xLinie = self._geometrie()
		margine = max(4, h // 10)
		inaltimeCutie = h - 2 * margine
		chenar = max(2, int(3 * f))
		rand_focus = None if self.inLista else self.randuri[self.rand]
		intrari = []
		for stanga, dreapta in self.asezare:
			e = [None]
			if dreapta is not None or (self.douaColoane and stanga != 'nume'):
				# thin line between columns, on each filter row
				e.append(MultiContentEntryText(pos=(xLinie, margine), size=(max(1, int(2 * f)), inaltimeCutie), font=0,
					text='', backcolor=c['pista'], backcolor_sel=c['pista']))
			for x0, x1, g in ((0, xDreapta - int(16 * f) if xDreapta < w else w, stanga), (xDreapta, w, dreapta)):
				if g is None:
					continue
				focus = g == rand_focus
				if focus:
					e.append(MultiContentEntryText(pos=(x0, margine), size=(max(4, int(6 * f)), inaltimeCutie), font=0,
						text='', backcolor=c['focus'], backcolor_sel=c['focus']))
				eticheta = _('Nume') if g == 'nume' else X.titlu(g)
				sus = self.susEticheta if fontEticheta else self.susOptiune + margine
				e.append(MultiContentEntryText(pos=(x0 + xEticheta, sus), size=(lEticheta, h - sus), font=fontEticheta,
					flags=RT_HALIGN_LEFT, text=eticheta,
					color=c['focus'] if focus else c['eticheta'], color_sel=c['focus'] if focus else c['eticheta']))
				if g == 'nume':
					text = self._textCautat()
					focusText = focus and not self.peButon
					if text:
						arata, culoare = text + ('_' if focusText else ''), c['text']
					else:
						arata, culoare = ('_ ' if focusText else '') + _('Scrie cu tastele 0-9 sau apasă OK pentru tastatură'), c['stins']
					# "Update channel tracks" button at the end of the row (Right from "Name", OK)
					buton = _('Actualizează pistele canalelor') if self.index is not None else ''
					latButon = self._latimeOptiune(buton) if buton else 0
					xButon = w - int(16 * f) - latButon
					capatText = (xButon - int(12 * f)) if buton else (w - int(16 * f))
					latCaseta = capatText - xOptiuni
					chenarCaseta = c['alb'] if focusText else c['pista']
					if text and self._numePreaLung('  ' + arata, latCaseta - 2 * chenar):
						# name no longer fits: the whole row moves to the left and its tail is visible (what you write
						# now, with "_"), cut at the box edge. Box with border, then text aligned to the right, with a
						# margin like the two spaces on the left and on either side (Components/HdsCampText.py)
						spatiu = max(chenar, int(self.marimeRand * 0.5))
						e.append(MultiContentEntryText(pos=(xOptiuni, margine), size=(latCaseta, inaltimeCutie), font=0,
							flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text='', backcolor=c['pista'], backcolor_sel=c['pista'],
							border_width=chenar, border_color=chenarCaseta))
						e.append(MultiContentEntryText(pos=(xOptiuni + chenar + spatiu, margine + chenar), size=(latCaseta -
							2 * (chenar + spatiu), inaltimeCutie - 2 * chenar), font=0, flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER,
							text=arata, color=culoare, color_sel=culoare, backcolor=c['pista'], backcolor_sel=c['pista']))
					else:
						e.append(MultiContentEntryText(pos=(xOptiuni, margine), size=(latCaseta, inaltimeCutie),
							font=0, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER, text='  ' + arata, color=culoare, color_sel=culoare,
							backcolor=c['pista'], backcolor_sel=c['pista'], border_width=chenar, border_color=chenarCaseta))
					if buton:
						# box with border, then top text, as for options
						peEl = focus and self.peButon
						e.append(MultiContentEntryText(pos=(xButon, margine), size=(latButon, inaltimeCutie), font=0,
							flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER, text='', backcolor=c['pista'],
							backcolor_sel=c['pista'], border_width=chenar, border_color=c['alb'] if peEl else c['pista']))
						e.append(MultiContentEntryText(pos=(xButon + chenar, margine + self.susOptiune), size=(latButon -
							2 * chenar, inaltimeCutie - self.susOptiune - chenar), font=0, flags=RT_HALIGN_CENTER,
							text=buton, color=c['text'], color_sel=c['text'], backcolor=c['pista'], backcolor_sel=c['pista']))
				else:
					self._randFiltru(e, g, focus, x0 + xOptiuni, x1 - int(16 * f), margine, inaltimeCutie, chenar)
			intrari.append(e)
		self._puneFiltre(intrari)
		self._paginaFiltre()

	def _numePreaLung(self, scris, latime):
		"""Written name (how it is drawn, with leading spaces and "_") does not fit in `latime` pixels? Without measurement
		(other core, tests on PC): False, meaning the drawing so far."""
		m = self.masuraNume
		return m is not None and m.preaLat(scris, latime)

	def _puneFiltre(self, intrari):
		"""On the screen, only the changed rows are redrawn (at OK on an option: a single row).

		The receiver draws directly into the visible image (without a second page): setList would clear the whole list
		and write the rows only after, and the clearing would be seen as a black flicker. invalidateEntry only refreshes
		the changed row band. The list given to setList remains the same object, changed on the spot."""
		vechi = self.intrariFiltre
		if len(vechi) != len(intrari) or self['filtre'].list is not vechi:
			self.intrariFiltre = intrari
			self['filtre'].setList(intrari)
			return
		for i, e in enumerate(intrari):
			if e != vechi[i]:
				vechi[i] = e
				self['filtre'].l.invalidateEntry(i)

	def _paginaFiltre(self):
		"""Filter rows can be more than fit (on one column, 13 with tracks; HDSatelit skin has room for 7): the list
		moves to the page of the row with focus, page by page, like any enigma2 list (moveSelectionTo, elistbox.cpp
		203-225); on the same page nothing moves. After a setList (other list) the page is set again."""
		if self.inLista:
			return
		r = self._randCurent()
		pagina = (self['filtre'].list, r // max(1, self.randuriVazute))
		if self._pagina is None or self._pagina[0] is not pagina[0] or self._pagina[1] != pagina[1]:
			self._pagina = pagina
			self['filtre'].moveToIndex(r)

	def _randFiltru(self, e, g, focus, x0, x1, margine, h, chenar):
		c = self.c
		optiuni = self.index.optiuni.get(g, ())
		if not optiuni:
			return
		col = min(self.coloana[g], len(optiuni) - 1)
		self.coloana[g] = col
		spatiu = max(6, int(self.marimeRand * 0.45))
		sageata = int(self.marimeRand * 1.1)
		# offset: the option with focus must be visible
		start = min(self.decalaj[g], col)
		while True:
			x = x0 + (sageata if start > 0 else 0)
			ultima = start - 1
			for k in range(start, len(optiuni)):
				lat = self._latimeOptiune(optiuni[k][1])
				rezerva = sageata if k < len(optiuni) - 1 else 0
				if x + lat + rezerva > x1 and k > start:
					break
				x += lat + spatiu
				ultima = k
			if col <= ultima or start >= col:
				break
			start += 1
		self.decalaj[g] = start
		x = x0
		if start > 0:
			e.append(MultiContentEntryText(pos=(x, 0), size=(sageata, h + 2 * margine), font=0,
				flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER, text='<', color=c['eticheta'], color_sel=c['eticheta']))
			x += sageata
		for k in range(start, ultima + 1):
			v, eticheta, _n = optiuni[k]
			lat = self._latimeOptiune(eticheta)
			ales = v in self.selectie[g]
			cursor = focus and k == col
			fundal = c['ales'] if ales else c['pista']
			culoare = c['alesText'] if ales else (c['stins'] if self._optiuneGoala(g, v) else c['text'])
			# top text, at the same y in all boxes (centered by letter outline, "HD 720p" would sit higher than
			# "SD"); the border remains that of the whole box
			e.append(MultiContentEntryText(pos=(x, margine), size=(lat, h), font=0,
				flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER, text='', backcolor=fundal, backcolor_sel=fundal,
				border_width=chenar, border_color=c['alb'] if cursor else fundal))
			e.append(MultiContentEntryText(pos=(x + chenar, margine + self.susOptiune), size=(lat - 2 * chenar,
				h - self.susOptiune - chenar), font=0, flags=RT_HALIGN_CENTER, text=eticheta, color=culoare,
				color_sel=culoare, backcolor=fundal, backcolor_sel=fundal))
			x += lat + spatiu
		if ultima < len(optiuni) - 1:
			e.append(MultiContentEntryText(pos=(x1 - sageata, 0), size=(sageata, h + 2 * margine), font=0,
				flags=RT_HALIGN_CENTER | RT_VALIGN_CENTER, text='>', color=c['eticheta'], color_sel=c['eticheta']))

	def _generatie(self):
		i = self.index
		return None if i is None else (id(i), i.masurari_marcaj[1], i.piste_aplicate)

	def _randRezultat(self, canal):
		"""Row of a channel from the results list (list construction function), from memory when ready.

		The core calls it during drawing, after it has cleared the row band; on the receiver the drawing is seen on the spot,
		so while Python works here the band remains empty (flicker from checking a filter). The rows that are to be seen
		are built before (_pregatesteRanduri), and here remain reads from memory. Memory is cleared at another index
		or when other measurements or tracks have been applied (other labels on rows)."""
		gen = self._generatie()
		if gen != self._generatieRez:
			self._generatieRez = gen
			self._randuriRez = {}
		r = self._randuriRez.get(id(canal))
		if r is None or r[0] is not canal:
			if len(self._randuriRez) >= MAX_RANDURI_GATA:
				self._randuriRez = {}
			r = self._randuriRez[id(canal)] = (canal, self._construiesteRand(canal))
		return r[1]

	def _pregatesteRanduri(self, de_la, pana_la):
		"""Result rows [de_la, pana_la) built in memory, before the list draws them."""
		for canal in (self.rezultate or ())[max(0, de_la):max(0, pana_la)]:
			self._randRezultat(canal)

	def _pregatesteInJurul(self, pas):
		"""Before a movement in the results list: rows of the page where the cursor can reach (step = how many
		rows it jumps: 1 at Up/Down, one page at Left/Right; negative upwards)."""
		i = self['rezultate'].getSelectionIndex() or 0
		n = self.randuriRez + 1
		if pas > 0:
			self._pregatesteRanduri(i, i + pas + n)
		else:
			self._pregatesteRanduri(i + pas - n, i + 1)

	def _construiesteRand(self, canal):
		c = self.c
		h = self.inaltimeRez
		acces = canal.eticheta_acces()
		culoareAcces = c['bun'] if canal.acces == 'fta' else c['chihlimbar']
		culoareCod = c['text2'] if canal.cod_sigur else c['stins']
		rez, cod = canal.rez_eticheta, canal.eticheta_cod()
		culoareRez = c['text']
		if canal.radio and not cod:
			# a radio station has no image: in the image columns, sound (if known), in the type color
			# ("Radio"), so "MPEG" is not read as image encoding ("MPEG-2" at TV channels)
			rez, cod = X.eticheta_mod_sunet(canal), X.eticheta_format_sunet(canal)
			culoareCod = culoareRez = c['focus']
		colRez = self.colRez
		if not rez and not cod and getattr(canal, 'ansamblu', ''):
			# a DAB+ / DVB-T2 satellite station without sound data: its ensemble, on the image and encoding columns
			rez = canal.ansamblu
			colRez = (self.colRez[0], self.colCod[0] + self.colCod[1] - self.colRez[0])
			culoareRez = c['text2']
		v = RT_VALIGN_CENTER
		return [None,
			MultiContentEntryText(pos=(self.colNume[0], 0), size=(self.colNume[1], h), font=0, flags=RT_HALIGN_LEFT | v,
				text=canal.nume_afisat(), color=c['stins'] if canal.fara_nume else c['text'], color_sel=c['alb']),
			MultiContentEntryText(pos=(self.colPoz[0], 0), size=(self.colPoz[1], h), font=1, flags=RT_HALIGN_LEFT | v,
				text=canal.eticheta_pozitie(), color=c['text2'], color_sel=c['alb']),
			MultiContentEntryText(pos=(self.colTip[0], 0), size=(self.colTip[1], h), font=1, flags=RT_HALIGN_LEFT | v,
				text=X.eticheta_tip(canal.tip), color=c['focus'], color_sel=c['alb']),
			MultiContentEntryText(pos=(colRez[0], 0), size=(colRez[1], h), font=1, flags=RT_HALIGN_LEFT | v,
				text=rez, color=culoareRez, color_sel=c['alb']),
			MultiContentEntryText(pos=(self.colCod[0], 0), size=(self.colCod[1], h), font=1, flags=RT_HALIGN_LEFT | v,
				text=cod, color=culoareCod, color_sel=c['alb']),
			MultiContentEntryText(pos=(self.colAcces[0], 0), size=(self.colAcces[1], h), font=1, flags=RT_HALIGN_RIGHT | v,
				text=acces, color=culoareAcces, color_sel=c['alb']),
		]

	# ------------------------------------------------------------ keys

	def _nimic(self):
		pass

	def _focusPe(self, g):
		if g != 'nume':
			self.peButon = False
		self.rand = self.randuri.index(g)
		r, parte = self.locuri[g]
		if r > 0:
			self.parte = parte

	def keyUp(self):
		"""Top row, in the same column (in the other, if this one has no group there); from the list, the last row."""
		if self.index is None:
			return
		if self.inLista:
			if self['rezultate'].getSelectionIndex() > 0:
				self._pregatesteInJurul(-1)
				self['rezultate'].up()
				return
			self.inLista = False
			self._focusPe(self._grupPeRand(len(self.asezare) - 1, self.parte))
		else:
			r = self._randCurent()
			if r == 0:
				return
			self._focusPe(self._grupPeRand(r - 1, self.parte))
		self._deseneazaFiltre()
		self._focusLista()

	def keyDown(self):
		"""Bottom row, in the same column (from "Name", in the last used column); from the last row, the list."""
		if self.inLista:
			self._pregatesteInJurul(1)
			self['rezultate'].down()
			return
		if self.index is None:
			return
		r = self._randCurent()
		if r == 0 and self.peButon:
			# from the button, Down enters the right column (the button sits above it)
			self.peButon = False
			self.parte = 1
		if r < len(self.asezare) - 1:
			self._focusPe(self._grupPeRand(r + 1, self.parte))
		elif self.rezultate:
			self.inLista = True
		else:
			return
		self._deseneazaFiltre()
		self._focusLista()

	def keyLeft(self):
		self._muta(-1, True)

	def keyRight(self):
		self._muta(1, True)

	def keyLeftRepetat(self):
		self._muta(-1, False)

	def keyRightRepetat(self):
		self._muta(1, False)

	def _muta(self, pas, sare=False):
		"""Neighboring option in the row. At the end of the row, a new press (jump) goes to the other column: Right from the
		last option on the left leads to the first option on the right, Left from the first on the right to the last on the left."""
		if self.inLista:
			self._pregatesteInJurul(pas * self.randuriRez)
			if pas < 0:
				self['rezultate'].pageUp()
			else:
				self['rezultate'].pageDown()
			return
		g = self.randuri[self.rand]
		if g == 'nume':
			# on "Name": Right goes to "Update channel tracks" button, Left back to name
			if self.index is not None and sare and self.peButon != (pas > 0):
				self.peButon = pas > 0
				self._deseneazaFiltre()
				self._focusLista()
			return
		n = len(self.index.optiuni.get(g, ()))
		col = self.coloana[g] + pas
		if 0 <= col < n:
			self.coloana[g] = col
			self._deseneazaFiltre()
			return
		if not sare:
			return
		r, parte = self.locuri[g]
		if parte + pas not in (0, 1):
			return
		vecin = self.asezare[r][parte + pas]
		if vecin is None:
			return
		m = len(self.index.optiuni.get(vecin, ()))
		self.coloana[vecin] = 0 if pas > 0 else max(0, m - 1)
		self._focusPe(vecin)
		self._deseneazaFiltre()
		self._focusLista()

	def keyOk(self):
		if self.inLista:
			cur = self['rezultate'].getCurrent()
			if cur:
				self.close(cur[0])
			return
		g = self.randuri[self.rand]
		if g == 'nume':
			if self.peButon:
				self.keyMeniu()
			else:
				self.keyTastatura()
			return
		if self.index is None:
			return
		optiuni = self.index.optiuni.get(g, ())
		if not optiuni:
			return
		v = optiuni[min(self.coloana[g], len(optiuni) - 1)][0]
		radio = X.numai_radio(self.selectie)
		if v in self.selectie[g]:
			self.selectie[g].discard(v)
		else:
			self.selectie[g].add(v)
		if X.numai_radio(self.selectie) != radio:
			# only radio (or no longer): image rows hide or appear
			self._randuriDinIndex()
		self._filtreaza()

	def keyCancel(self):
		self.close(None)

	# ------------------------------------------------------------ "Update tracks" (MENU or top button)

	def keyMeniu(self):
		if self.index is None:
			return
		toate = canale_de_citit(self.index.canale)
		gasite = canale_de_citit(self.rezultate or [])
		fara = [c for c in toate if fara_piste(c)]
		lista = []
		# short rows, with number visible (choice title says what is updated)
		if gasite and len(gasite) < len(toate):
			lista.append((_('Canalele găsite acum (%d)') % len(gasite), gasite))
		if fara:
			lista.append((_('Canalele fără piste știute (%d)') % len(fara), fara))
		if toate:
			lista.append((_('Toate canalele (%d)') % len(toate), toate))
		if not lista:
			self.session.open(MessageBox, _('Niciun canal de satelit, cablu sau terestru de citit.'), MessageBox.TYPE_INFO,
				timeout=8)
			return
		self.session.openWithCallback(self._aleasActualizare, ChoiceBox,
			title=X.semnPiste(_('Actualizează pistele: teletext, subtitrări, sunetul, HbbTV')), list=lista)

	def _aleasActualizare(self, alegere):
		if not alegere:
			return
		grupuri = P.transpondere_din_canale(alegere[1])
		if not grupuri:
			return
		if _inregistrari(self.session):
			self.session.open(MessageBox, _('În timpul unei înregistrări nu se poate: tunerul e ocupat.'),
				MessageBox.TYPE_INFO, timeout=8)
			return
		motor = P.are_motor()
		rel = P.reluare(grupuri, P.citeste_stare())
		if rel is None:
			self._intreaba(grupuri, motor)
			return
		ramase, n, facute = rel

		def ales(raspuns):
			if not raspuns:
				return
			if raspuns[1] == 'continua':
				self._intreaba(ramase, motor, facute, n)
			else:
				self._intreaba(grupuri, motor)
		self.session.openWithCallback(ales, ChoiceBox, title=P.text_reluare(n, len(grupuri)),
			list=[(_('Continuă'), 'continua'), (_('De la capăt'), 'capat')])

	def _intreaba(self, grupuri, motor, facute=None, inainte=0):
		# positions where the receiver never caught a signal (Components/HdsIstoricSemnal.py): left, or tried at
		# choice (then left after P.Update.PRAG_NEPRINSA transponders without tuning)
		neprinse = P.pozitii_neprinse(grupuri)
		fara = P.fara_pozitii(grupuri, neprinse)
		if neprinse and fara:
			# first if they are also tried (NO, default: left), then the usual question, with the duration of the chosen plan
			def ales(da=None):
				if da:
					self._confirma(grupuri, motor, facute, inainte, neprinse=neprinse)
				else:
					self._confirma(fara, motor, facute, inainte, lasate=neprinse)
			self.session.openWithCallback(ales, MessageBox, P.text_intrebare_neprinse(neprinse), MessageBox.TYPE_YESNO,
				default=False)
			return
		self._confirma(grupuri, motor, facute, inainte)

	def _confirma(self, grupuri, motor, facute=None, inainte=0, neprinse=None, lasate=None):
		if motor:
			# ANT0712A (request: "No antenna moves on the receiver without a «Yes». Move what you want"): on the motor antenna
			# the transition starts directly, and the plan (duration, positions towards which the motor moves) is a row of a few seconds;
			# the choice of unreached positions (_intreaba) remains, because it chooses the plan
			info = P.text_confirmare(grupuri, motor, intrebare=False)
			if self._porneste(grupuri, motor, facute, inainte, neprinse, lasate):
				return    # did not start: window says why, without the plan row
			try:
				from Tools import Notifications
				# over the transition screen, now (AddPopup would wait for return to program)
				Notifications.AddPopupAcum(self.session, info, MessageBox.TYPE_INFO, 8)
			except Exception as e:
				print("[HdsCautareCanale] randul planului: %r" % (e,))
			return
		self.session.openWithCallback(lambda da=None: da and self._porneste(grupuri, motor, facute, inainte, neprinse,
			lasate), MessageBox, P.text_confirmare(grupuri, motor), MessageBox.TYPE_YESNO, default=not motor)

	def _porneste(self, grupuri, motor, facute=None, inainte=0, neprinse=None, lasate=None):
		eroare = porneste_actualizare(self.session, grupuri, motor, self._dupaActualizare, facute, inainte, neprinse,
			lasate)
		if eroare:
			self.session.open(MessageBox, eroare, MessageBox.TYPE_INFO, timeout=8)
		return eroare

	def _dupaActualizare(self, stare=None):
		"""New tracks enter filters: new index (prepared in background) replaces the current one, rows are rebuilt
		(new rows and languages may appear), results once (_puneIndex)."""
		# same object (index from memory rebuilt on the spot) is also set again
		self.reface = True
		try:
			cere_index(self._indexGata)
		except Exception as e:
			_jurnal('dupa actualizare: %s' % e)
			return
		if stare:
			self.session.open(MessageBox, P.text_rezultat(stare), MessageBox.TYPE_INFO, timeout=10)

	def keyRosu(self):
		""""Clear filters": new search. Name and all filters cleared, list memory forgotten (channel list
		no longer reopens search), results = usual list (cursor up when they changed), focus on "Name"."""
		if self.index is None:
			return
		self.sms.nextKey()
		self.text, self.inAsteptare = '', ''
		uita_cautarea(self.radio)
		self.tinte = ()
		radio = X.numai_radio(self.selectie)
		for g in X.GRUPURI:
			self.selectie[g] = set()
		self.inLista = False
		self.peButon = False
		self._focusPe('nume')
		if radio:
			self._randuriDinIndex()
		self._filtreaza()

	def keyAlbastru(self):
		if self.inLista:
			self.inLista = False
		elif self.rezultate:
			self.inLista = True
		else:
			return
		self._deseneazaFiltre()
		self._focusLista()

	def keyStergeLitera(self):
		if self.inAsteptare:
			self.sms.nextKey()
			self.inAsteptare = ''
		elif self.text:
			self.text = stergeUltimaLitera(self.text)
		else:
			return 1
		self._filtreazaText()
		return 1

	def keyCifra(self, n):
		litera = self.sms.getKey(n)      # different key than before: old letter is confirmed (_letterConfirmed)
		if litera is None:
			return
		self.inAsteptare = litera
		if len(LITERE_SMS[n]) == 1:      # 0 and 1: a single value, confirmed on the spot
			self.sms.nextChar()
		self._filtreazaText()

	def _literaConfirmata(self):
		if self.inAsteptare:
			self.text += self.inAsteptare
			self.inAsteptare = ''
			if self.index is not None:
				self._deseneazaFiltre()

	def keyAscii(self):
		"""A USB keyboard (or PC keyboard in emulator). Anything that is not a letter or sign (Enter, Esc) is
		not consumed (0), so OK and EXIT reach their map."""
		try:
			cod = getPrevAsciiCode()
		except Exception:
			return 0
		if cod in (8, 127):
			self.keyStergeLitera()
			return 1
		ch = chr(cod)
		if not ch.isprintable():
			return 0
		self.sms.nextKey()
		self.text += self.inAsteptare + ch
		self.inAsteptare = ''
		self._filtreazaText()
		return 1

	def keyTastatura(self):
		self.sms.nextKey()
		self.text += self.inAsteptare
		self.inAsteptare = ''
		self.session.openWithCallback(self._dinTastatura, VirtualKeyBoard, title=_('Numele canalului'), text=self.text)

	def _dinTastatura(self, text=None):
		if text is None:
			return
		self.text = text.strip()
		self.inAsteptare = ''
		self._filtreaza()
