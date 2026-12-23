# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsIptvLucru: brings lists in the background and adds them to the channel list, without rebooting. Same queue for
# the TV screen (Screens/IptvSetup.py), for the /iptv web page, and for daily refresh.
#
# THREADS: a single worker thread, one source at a time: network, list reading, and file writing. On the enigma2 thread, only the
# linking in bouquets.tv and reloading of bouquets remains, at the end, requested by a eTimer that watches the result (pull:
# reactor.callFromThread does not promptly wake the image loop). The old list remains as long as the new one is not ready; an error
# deletes nothing. Bouquets are reloaded only if something has changed and not while the Channel Editor is open.
#
# Without enigma2 (PC tests), tasks can be run directly with work().

import os
import sys
import threading
import time

from Components import HdsIptvSurse as I
from Components import HdsIptvClient as C

INTERVAL_S = 24 * 3600
PRIMA_DUPA_PORNIRE_S = 90
PAS_S = 60              # How many times the daily clock looks if it is time, in seconds (receiver clock can jump).
PAUZE_DUPA_ESEC_S = (15 * 60, 3600, 3 * 3600)   # A failed refresh resumes after this (first, second, then always third), not after 24 h: big servers
                                                # sometimes stay silent for tens of seconds, and the list and guide remained old for whole days.
_REFACERE = "*refacere"  # In queue: only bouquets again, after a deletion.

_lacat = threading.Lock()
_coada = []
_automate = set()
_atasare_ceruta = False
_fir = None
_in_lucru = None
_rezultate = []         # [(sursa_id, message or "", changed)]
_ultimele = {}          # sursa_id -> message of the last attempt ("" = worked): web page reads it after it finished
_de_incarcat = False
_ascultatori = []
_ceas = None
_ceas_zilnic = None
_ceas_surse = None
_surse_prezente = False
_erori_redare = []
_eroare_amanata = None  # UI thread only: (translated text, display lifetime, deadline)
_pornit = None          # time.monotonic() at porneste(): guide is requested once after each interface start.
_ghid_cerut = set()     # Sources whose guide was requested from start (directly or after list).
_motive = {}            # sursa_id -> reason for the last failed attempt (motivCod), for screen and web page


def N_(text):
	return text


# VOD0112A (support AS346, 01.12.2026, SF8008 0.8.0): three new sources failed and the log said only "EroareIptv", and the
# user saw only "Server does not respond". Now the log has the code and type of failure, without address and without access data,
# and the screen and web page add the reason when we know it (HTTP response, name not found, server silence).
T_MOTIV_ADRESA = N_("Motivul: serverul a răspuns cu codul %d, adresa nu mai există. Cere adresa nouă de la furnizor.")
T_MOTIV_COD = N_("Motivul: serverul a răspuns cu codul %d.")
T_MOTIV_DNS = N_("Motivul: numele serverului nu se găsește (DNS). Verifică adresa scrisă.")
T_MOTIV_TIMEOUT = N_("Motivul: serverul nu a răspuns la timp.")
T_MOTIV_REFUZAT = N_("Motivul: serverul a refuzat legătura. Verifică portul din adresă.")
T_MOTIV_INCHIS = N_("Motivul: serverul a închis legătura înainte să răspundă.")


def motivCod(e):
	"""Reason for an EroareIptv, without address and without access data: ("http", code), ("dns",), ("timeout",), ("refused",), ("closed",),
	("ssl",), ("format",), ("network", exception type) or ()."""
	cod = getattr(e, "cod", 0) or 0
	if cod:
		return ("http", int(cod))
	if getattr(e, "dns", False):
		return ("dns",)
	retea = getattr(e, "retea", "") or ""
	if retea in ("timeout", "refuzat", "inchis", "ssl"):
		return (retea,)
	if getattr(e, "mesaj", "") in (C.E_NU_E_LISTA, C.E_NU_E_CONT, C.E_NU_E_PORTAL, C.E_FARA_CANALE):
		return ("format",)
	return ("retea", retea) if retea else ()


def _ascii(text):
	import unicodedata
	return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")


def textJurnal(e):
	"""Log row of a failed source: type, reason and message (without diacritics), without address."""
	m = motivCod(e)
	if not m:
		motiv = "fara alt motiv"
	elif m[0] == "http":
		motiv = "cod HTTP %d" % m[1]
	elif m[0] == "retea":
		motiv = "retea %s" % m[1]
	else:
		motiv = m[0]
	return "%s, %s, mesaj: %s" % (type(e).__name__, motiv, _ascii(getattr(e, "mesaj", "")))


def textMotiv(sursa_id, traduce=lambda x: x):
	"""Reason for the last source failure, translated, for the person who added or changed it; "" when we know no more than the message."""
	m = _motive.get(sursa_id) or ()
	if not m:
		return ""
	if m[0] == "http":
		return traduce(T_MOTIV_ADRESA if m[1] in (404, 410) else T_MOTIV_COD) % m[1]
	text = _TEXTE_MOTIV.get(m[0])
	# ssl, format, network: the message above already says everything we know.
	return traduce(text) if text else ""


_TEXTE_MOTIV = {"dns": T_MOTIV_DNS, "timeout": T_MOTIV_TIMEOUT, "refuzat": T_MOTIV_REFUZAT, "inchis": T_MOTIV_INCHIS}


def textPentruOm(sursa_id, mesaj, traduce=lambda x: x):
	"""Message of a failed attempt (translated), with the reason on the next line when we know it."""
	if not mesaj:
		return ""
	motiv = textMotiv(sursa_id, traduce)
	return traduce(mesaj) + ("\n" + motiv if motiv else "")


def eroareRedare(sid, mesaj, al_sursei=True):
	"""The person finds out why the channel did not start; on the source card remains only what belongs to the source, a removed channel does not spoil the whole list."""
	if al_sursei:
		I.actualizeazaSursa(sid, eroare=mesaj)
	with _lacat:
		if mesaj not in _erori_redare:
			_erori_redare.append(mesaj)
	trezeste()


# ------------------------------------------------------------------ waking the enigma2 thread (PRF0212C)
# Until 0.8.0 the _onTick clock (400 ms) ran as long as there were IPTV sources, even with nothing to do: 2,5 wakeups per
# second of the main thread on .129, with TV on. Now the clock runs only while there is something to do (a job, its results, a
# postponed reload, guide to announce or import); what comes from other threads (a playback error, guide ready) wakes the
# enigma2 thread through a pipe watched by eSocketNotifier (reactor.callFromThread does not wake the image loop promptly,
# see file header), and the wakeup starts the clock. Without pipe (probes, an error in making it) the clock runs as
# before, as long as sources exist.
_trezire = None   # (read, write, notifier), done on the enigma2 thread.


def trezeste():
	"""From any thread: _laTic runs soon on the enigma2 thread, and its clock starts."""
	t = _trezire
	if t is None:
		return
	try:
		os.write(t[1], b"x")
	except OSError:
		pass


def _pregatesteTrezirea():
	"""On the enigma2 thread, only once."""
	global _trezire
	if _trezire is not None or threading.current_thread() is not threading.main_thread():
		return
	try:
		from enigma import eSocketNotifier
	except ImportError:
		return
	citire = scriere = notificator = None
	try:
		citire, scriere = os.pipe()
		os.set_blocking(citire, False)
		os.set_blocking(scriere, False)
		notificator = eSocketNotifier(citire, 1)
		notificator.callback.append(_peTrezire)
	except Exception as e:
		# Release the notifier before its fd can be reused by the next attempt.
		if notificator is not None:
			try:
				notificator.stop()
			except Exception:
				pass
		for fd in (citire, scriere):
			if fd is not None:
				try:
					os.close(fd)
				except OSError:
					pass
		_jurnal("fara pipe de trezire (%s): ceasul merge cat exista surse" % type(e).__name__)
		return
	_trezire = (citire, scriere, notificator)


def _peTrezire(evenimente=None):
	try:
		while os.read(_trezire[0], 256):
			pass
	except OSError:
		pass
	_pornesteCeasul()
	_laTic()


def _ghidPePrincipal():
	"""The guide has something to do on the enigma2 thread (announcement after an import, pending batches)."""
	try:
		from Components import HdsIptvEpg
		return HdsIptvEpg.areDeLucratPePrincipal()
	except (ImportError, AttributeError):
		return False


def _jurnal(text):
	print("[HdsIptvLucru] %s" % text)


def lucreaza(sursa_id, automat=False):
	"""A job: brings source channels and writes files. Runs on the work thread, not on the enigma2 thread. -> (error
	message or "", bouquets changed)."""
	if sursa_id == _REFACERE:
		return "", _inLista() and I.scrieBuchete()
	s = I.sursa(sursa_id)
	if s is None:
		return "", False
	if s.get("neconectata"):
		# Only an explicit request for this source activates the daily update.
		I.actualizeazaSursa(sursa_id, neconectata=False)
		s["neconectata"] = False
	# Only a new source or an explicit refresh may attach a missing root.
	initial = _inLista()
	if automat and not initial:
		return None, False
	def publish():
		global _atasare_ceruta
		nonlocal initial
		if initial and not _inLista():
			return False
		changed = I.scrieBuchete()
		if not initial and os.path.isfile(os.path.join(I.DIRECTOR, I.BUCHET_RADACINA)):
			with _lacat:
				_atasare_ceruta = True
			initial = True
			return True
		return changed
	def live_gata(canale):
		global _de_incarcat
		with I._LACAT:
			I.scrieCanale(sursa_id, I.pastreazaDinBuchete(sursa_id, canale))
			I.actualizeazaSursa(sursa_id, nou=False, canale=len(canale), eroare="")
			s["nou"] = False
			schimbat = publish()
		with _lacat:
			_de_incarcat = _de_incarcat or schimbat
		_jurnal("sursa %s: %d canale TV salvate, catalogul continua" % (sursa_id, len(canale)))
	try:
		try:
			from Components.config import config
			live_intai = bool(config.usage.hds_iptv_live_intai.value)
		except Exception:
			live_intai = False
		canale, info = C.aduce(s, canale_gata=live_gata) if live_intai and s.get("fel") == "m3u" else C.aduce(s)
	except C.EroareIptv as e:
		_jurnal("sursa %s: %s" % (sursa_id, textJurnal(e)))
		_motive[sursa_id] = motivCod(e)
		with I._LACAT:
			return (None, False) if _portalSchimbat(s) else _aEsuat(s, e.pentruOm(), e.expira)
	except Exception as e:
		# Type, not text: text can contain the address.
		_jurnal("sursa %s: %s" % (sursa_id, type(e).__name__))
		_motive.pop(sursa_id, None)
		with I._LACAT:
			return (None, False) if _portalSchimbat(s) else _aEsuat(s, C.E_NU_RASPUNDE)
	_motive.pop(sursa_id, None)
	with I._LACAT:
		if _portalSchimbat(s):
			return None, False
		I.scrieCanale(sursa_id, I.pastreazaDinBuchete(sursa_id, canale))
		del canale
		C.cerePiconuri(s)
		catalog = info.pop("catalog", None)
		if catalog is not None:
			I.scrieCatalog(sursa_id, catalog)
		I.actualizeazaSursa(sursa_id, eroare="", ora=I.acum(), ora_incercare=I.acum(), nou=False, esecuri=0, **info)
	return "", publish()


def _portalSchimbat(s):
	"""Response started with other data does not rewrite channels or the new account error."""
	if s.get("fel") != "stalker":
		return False
	acum = I.sursa(s["id"]) or {}
	return _datePortal(s) != _datePortal(acum)


def _datePortal(s):
	return tuple(s.get(k) or "" for k in ("portal", "mac", "user_agent", "referer", "x_user_agent", "stb_type"))


def _aEsuat(s, mesaj, expira=0):
	"""A newly written source that never worked does not remain in the list: the person sees why and corrects. One that worked keeps its
	channels and shows the error."""
	if s.get("nou"):
		I.stergeSursa(s["id"])
		return mesaj, False
	info = {"expira": expira} if expira else {}
	esecuri = int(s.get("esecuri") or 0) + 1
	pauza = PAUZE_DUPA_ESEC_S[min(esecuri, len(PAUZE_DUPA_ESEC_S)) - 1]
	# daily clock resumes source when ora_incercare has INTERVAL_S behind; we set it so it comes after the pause
	I.actualizeazaSursa(s["id"], eroare=mesaj, ora_incercare=I.acum() - INTERVAL_S + pauza, esecuri=esecuri, **info)
	return mesaj, False


def _bucla():
	global _fir, _in_lucru, _de_incarcat
	while True:
		with _lacat:
			if not _coada:
				_fir = None
				_in_lucru = None
				return
			_in_lucru = _coada.pop(0)
			automat = _in_lucru in _automate
			_automate.discard(_in_lucru)
		inceput = I.sursa(_in_lucru)
		mesaj, schimbat = lucreaza(_in_lucru, automat=True) if automat else lucreaza(_in_lucru)
		if mesaj is None:
			continue
		with I._LACAT:
			acum = I.sursa(_in_lucru)
			if inceput and acum and _portalSchimbat(inceput):
				with _lacat:
					_de_incarcat = _de_incarcat or schimbat
				continue
			with _lacat:
				_rezultate.append((_in_lucru, mesaj, schimbat))
				_ultimele[_in_lucru] = mesaj
				if schimbat:
					_de_incarcat = True
			trezeste()
		if not mesaj and _in_lucru != _REFACERE:
			s = I.sursa(_in_lucru)
			if s:
				try:
					from Components import HdsIptvEpg, HdsIptvSigle
					HdsIptvEpg.cere(s, None)
					HdsIptvSigle.cere(s, I.citesteCanale(s["id"]))
				except Exception as e:
					_jurnal("sigle/ghid: %s" % type(e).__name__)


def _pornesteFirul():
	global _fir
	with _lacat:
		if _fir is not None:
			return
		_fir = threading.Thread(target=_bucla, name="HdsIptvLucru")
		_fir.daemon = True
		_fir.start()


def inLucru(sursa_id=None):
	"""Working now (on the given source, or any)."""
	with _lacat:
		if sursa_id is None:
			return _in_lucru is not None or bool(_coada)
		return _in_lucru == sursa_id or sursa_id in _coada


def cere(sursa_id, din_nou=False, automat=False):
	"""Source enters queue, only once. Listeners find out the result. din_nou: even if it is currently being worked on, because what is brought
	now started with previous settings."""
	with _lacat:
		if (din_nou or sursa_id != _in_lucru) and sursa_id not in _coada:
			_coada.append(sursa_id)
			if automat:
				_automate.add(sursa_id)
		if not automat:
			_automate.discard(sursa_id)
	_pornesteFirul()
	_pornesteCeasul()


def ultimulMesaj(sursa_id):
	return _ultimele.get(sursa_id, "")


def adaugaSiCere(s):
	"""Source written by person: in the list, and the work thread brings the channels. -> source, or None when the list is full."""
	with I._LACAT:
		veche = I.sursa(s["id"])
		portal_schimbat = bool(veche and s.get("fel") == "stalker" and _datePortal(veche) != _datePortal(s))
		if veche is None:
			s = dict(s, nou=True)
		rez = I.adaugaSursa(s)
		if rez is not None:
			C.reiaPortal(s)
			if portal_schimbat:
				with _lacat:
					_rezultate[:] = [r for r in _rezultate if r[0] != rez["id"]]
					_ultimele.pop(rez["id"], None)
	if rez is not None:
		if threading.current_thread() is threading.main_thread():
			_dupaAdaugare(rez["id"], portal_schimbat)
		else:
			from twisted.internet import reactor
			reactor.callFromThread(_dupaAdaugare, rez["id"], portal_schimbat)
	return rez


def _dupaAdaugare(sursa_id, portal_schimbat):
	"""Clocks and work start remain on the interface thread."""
	pornesteCeasulZilnic()
	if portal_schimbat:
		cere(sursa_id, din_nou=True)
	else:
		cere(sursa_id)


def verificaPlayerePortaluri():
	"""VOD0112A: Stalker portal channels in bouquets have the current player (HdsIptvSurse.playerBuchet: 5002 when ServiceApp
	is loaded and option is Yes). After an interface start where ServiceApp came or left, bouquets are written again
	(only what changed). Reads only: surse.json and portal bouquet headers. -> True if bouquets were requested again."""
	for s in I.citesteSurse():
		if s.get("fel") != "stalker":
			continue
		acum = I.playerInBuchete(s)
		if acum is not None and acum != I.playerBuchet(s):
			_jurnal("portalul %s: buchetele din nou cu playerul %s" % (s["id"], I.playerBuchet(s)))
			cere(_REFACERE, din_nou=True)
			return True
	return False


def playerePortaluriSchimbate(*_argumente):
	"""Option "Stalker portals via 5002 player" changed (UsageConfig, notification): portal bouquets again."""
	try:
		verificaPlayerePortaluri()
	except Exception as e:
		_jurnal("playerul portalurilor: %s" % type(e).__name__)


def cereToate():
	for s in I.citesteSurse():
		if not s.get("neconectata"):
			cere(s["id"])


def asculta(functie):
	if functie not in _ascultatori:
		_ascultatori.append(functie)


def nuAsculta(functie):
	if functie in _ascultatori:
		_ascultatori.remove(functie)


# ------------------------------------------------------------------ on thread enigma2

def _editorDeschis():
	"""Channel Editor keeps read bouquets in memory: a reload now would spoil its list. Waiting for it to close."""
	try:
		from Screens.InfoBar import InfoBar
		sesiune = InfoBar.instance.session
		ecrane = [sesiune.current_dialog] + [d[0] for d in sesiune.dialog_stack]
		return any(type(e).__name__.startswith("HdsEditorCanale") for e in ecrane if e is not None)
	except Exception:
		return False


def reincarca():
	"""Bouquets again in kernel and search index up to date. On the enigma2 thread."""
	global _atasare_ceruta
	with _lacat:
		attach = _atasare_ceruta
		_atasare_ceruta = False
	try:
		# A pending native reload must not undo an intervening removal in the editor.
		exists = os.path.isfile(os.path.join(I.DIRECTOR, I.BUCHET_RADACINA))
		if (attach and exists) or (not exists and not I.areSurse()):
			I.leagaIndex()
		from enigma import eDVBDB
		inceput = time.monotonic()
		eDVBDB.getInstance().reloadBouquets()
		_jurnal("buchetele reincarcate, %d ms" % ((time.monotonic() - inceput) * 1000))
	except Exception as e:
		_jurnal("reincarcarea: %s" % type(e).__name__)


def timpCitire(text):
	"""How long the error window stays: 12 s, or more for long text (about 15 signs per second), at most 25 s."""
	return max(12, min(25, len(text or "") // 15))


def _arataEroare(erori, amanata):
	"""Return at most one recent error to retry on the existing UI timer."""
	from Screens.InfoBar import InfoBar
	from Screens.MessageBox import MessageBox
	s = InfoBar.instance.session
	acum = time.monotonic()
	if amanata is not None and acum >= amanata[2]:
		amanata = None
	# A popup hidden under a question will resume when the question closes.
	ecrane = [getattr(s, "current_dialog", None)] + [d[0] for d in getattr(s, "dialog_stack", ())]
	deschis = next((e.hdsEroareIptv for e in ecrane if hasattr(e, "hdsEroareIptv")), None)
	for mesaj in erori:
		text = _(mesaj)
		if text != deschis:
			durata = timpCitire(text)
			amanata = (text, durata, acum + durata)
			break
	if amanata is None or deschis is not None:
		return amanata
	# A reply can switch to the keyboard or close from the web between two ticks.
	semn = _modul("Screens.HdsAsistentaSemn")
	if semn is not None and semn.dialogPrioritar(s):
		return amanata
	timer = getattr(s, "delay_timer", None)
	if not getattr(s, "in_exec", True) or (timer is not None and timer.isActive()):
		return amanata
	text, durata, _termen = amanata
	dlg = s.open(MessageBox, text, MessageBox.TYPE_ERROR, timeout=durata)
	if dlg is not None:
		dlg.hdsEroareIptv = text
	return None


def _laTic():
	global _de_incarcat, _surse_prezente, _eroare_amanata
	try:
		from Components import HdsIptvEpg
		HdsIptvEpg.notifica()
	except (ImportError, AttributeError):
		pass
	with _lacat:
		erori = list(_erori_redare)
		del _erori_redare[:]
		rezultate = list(_rezultate)
		del _rezultate[:]
		incarc = _de_incarcat and not _editorDeschis()
		if incarc:
			_de_incarcat = False
		gata = _in_lucru is None and not _coada and not _de_incarcat
	if incarc:
		reincarca()
	if erori or _eroare_amanata is not None:
		try:
			_eroare_amanata = _arataEroare(erori, _eroare_amanata)
		except Exception as e:
			_eroare_amanata = None
			_jurnal("playback popup: %s" % type(e).__name__)
	if rezultate:
		try:
			from Components import HdsIptvAdrese
			if I.areSurse():
				HdsIptvAdrese.porneste()
		except Exception as e:
			_jurnal("adresa locala: %s" % type(e).__name__)
	for sursa_id, mesaj, schimbat in rezultate:
		for f in list(_ascultatori):
			try:
				f(sursa_id, mesaj, schimbat)
			except Exception as e:
				_jurnal("ascultator: %s" % type(e).__name__)
	if gata and not rezultate and _eroare_amanata is None and _ceas is not None and not _ghidPePrincipal():
		if not I.areSurse():
			_surse_prezente = False
			_ceas.stop()
		elif _trezire is not None:
			# Nothing to do: clock starts again at cere(), at wake (playback error, guide ready) or at list guard.
			_ceas.stop()


def _pornesteCeasul():
	global _ceas
	try:
		from enigma import eTimer
	except ImportError:
		return
	if _ceas is None:
		_ceas = eTimer()
		_ceas.callback.append(_laTic)
	_pregatesteTrezirea()
	_ceas.start(400, False)
	if _ceas_zilnic is None and I.areSurse():
		pornesteCeasulZilnic()


def stergeSiReface(sursa_id):
	"""Deletes a source and rebuilds bouquets on the work thread; its channels disappear from 'IPTV'. -> True if it was there."""
	if not I.stergeSursa(sursa_id):
		return False
	# A running rebuild may have finished writing before this deletion.
	cere(_REFACERE, din_nou=True)
	return True


def aplicaAscunse(sursa_id, ascunse):
	"""Person chose which groups are visible: channel list is rebuilt on the spot from what is on disk, then, if something reappears or if the list had
	been cut at the ceiling, it is brought again, to include what was not there."""
	s = I.sursa(sursa_id)
	if s is None:
		return False
	vechi = set(s.get("ascunse") or ())
	ascunse = set(ascunse)
	if ascunse == vechi:
		return True
	I.actualizeazaSursa(sursa_id, ascunse=sorted(ascunse))
	cere(_REFACERE, True)
	if vechi - ascunse or s.get("taiate"):
		cere(sursa_id, True)
	return True


def _zilnic():
	"""Each source once a day, after receiver clock (looks once a minute). TV guide stays in interface memory and does not survive a
	restart, and it comes only after the list: when the list is not to be brought, the guide is requested alone, once, at
	PRIMA_DUPA_PORNIRE_S after startup (otherwise it remained empty until the next day's refresh)."""
	acum = time.time()
	if not _inLista():
		I.scriePorniri()
		return
	for s in I.citesteSurse():
		if s.get("neconectata"):
			continue
		ultima = s.get("ora_incercare") or 0
		if not 0 <= acum - ultima < INTERVAL_S:
			cere(s["id"], automat=True)
			_ghid_cerut.add(s["id"])
		elif s["id"] not in _ghid_cerut and _pornit is not None and time.monotonic() - _pornit >= PRIMA_DUPA_PORNIRE_S:
			_ghid_cerut.add(s["id"])
			if not I.optiune("ghid_pornire"):
				continue
			try:
				from Components import HdsIptvEpg
				# PRF0112C: after an interface restart the guide comes first from its copy (HdsIptvEpg._reiaCopia).
				HdsIptvEpg.cere(dict(s, _din_copie=True), None)
			except Exception as e:
				_jurnal("ghid: %s" % type(e).__name__)
	# Boot times kept in memory: on disk at most once at HdsIptvSurse.SCRIERE_PORNIRI_S.
	I.scriePorniri()
	# Search for real 4K channels, once a week, when the person is not watching an internet channel (Components/HdsIptv4K.py).
	if _pornit is not None and time.monotonic() - _pornit >= 2 * PRIMA_DUPA_PORNIRE_S:
		try:
			from Components import HdsIptv4K as K
			if not _in_lucru and not _coada and K.deRulat() and not K.omulSeUita():
				K.porneste()
		except Exception as e:
			_jurnal("4K: %s" % type(e).__name__)
	try:
		pazaListei()
	except Exception as e:
		_jurnal("paza listei: %s" % type(e).__name__)


# An absent file or index entry is a deletion, not a repair request.
LINISTE_S = 30
MAX_INCERCARI = 3   # rewrites of a root broken by a PC editor that did not help (memory full): no more until the next boot
_paza = {}


def _inLista():
	return I.radacinaInLista()


def _modul(nume):
	"""An image module only if already loaded (import or editor cannot work without it); nothing new loaded."""
	return sys.modules.get(nume)


def _listaInLucru():
	"""Image import (and internet lists, through its lock) or channel editor, on TV or web."""
	imp = _modul("Components.HdsImportSurse")
	try:
		if imp is not None and imp.ocupat():
			return True
	except Exception:
		pass
	ed = _modul("Components.HdsEditorCanale")
	try:
		if ed is not None and ed.sesiune() is not None:
			return True
	except Exception:
		pass
	return _editorDeschis()


def radacinaStricata(cale):
	"""EDC1312A (13.12.2026, EDT0712A C1/C6): IPTV root passed through a PC editor. dreamboxEDIT does not know bouquets in
	bouquets: throws away all FROM BOUQUET "subbouquet.hdsiptv_*" lines and leaves only #NAME and source markers (empty IPTV).
	E-Channelizer keeps them, but moves source markers up, all at once (groups no longer stay under their source). Image
	writes each source marker followed by its groups, and with a single group channels stay directly in the root. So that what
	the image writes alone does not look broken (sources without channels, a source with all groups empty): "without groups" only
	with groups left on disk (scrieBuchete deletes unused ones; editor leaves them orphaned), "moved up" only with a marker that
	has the name in the SERVICE row (image writes it empty, with name only in #DESCRIPTION; editors put it there). -> reason
	(short text for log) or "" when root is in image form."""
	try:
		with open(cale, encoding="utf-8", errors="surrogateescape", newline="") as f:
			text = f.read()
	except (IOError, OSError):
		return ""
	toate = [r.strip() for r in text.split("\n")]
	nume = next((r[6:].strip() for r in toate if r.startswith("#NAME ")), None)
	randuri = [r for r in toate if r.startswith("#SERVICE")]
	grupe = canale = marcaje = 0
	despartite = False   # A group between two markers: sources stay each with its groups.
	grupa_dupa_marcaj = False
	numite = False       # A marker with the name in the SERVICE row: rewritten by someone other than
	# image EDC1312A-3 (13.12.2026, test with real E-Channelizer on .133): E-Channelizer keeps groups, but removes all
	# #DESCRIPTION after them (group names) and puts in #NAME the name taken from bouquets.tv. Image always writes
	# "#NAME IPTV" and each group with #DESCRIPTION (_row), so groups without any name = rewritten by editor.
	cu_nume = sum(1 for i, r in enumerate(toate) if r.startswith("#SERVICE") and "FROM BOUQUET" in r
		and i + 1 < len(toate) and toate[i + 1].startswith("#DESCRIPTION"))
	for r in randuri:
		ref = r[8:].lstrip(": ")
		if "FROM BOUQUET" in ref:
			grupe += 1
			grupa_dupa_marcaj = grupa_dupa_marcaj or bool(marcaje)
		elif ref.startswith("1:64:"):
			despartite = despartite or grupa_dupa_marcaj
			marcaje += 1
			numite = numite or bool(":".join(ref.split(":")[11:]).strip())
		else:
			canale += 1
	if not grupe and not canale:
		if not I.scrisPeCalculator(text):   # emptied on the TV or in the web editor: the user's choice
			return ""
		try:
			orfane = any(n.startswith(I.PREFIX_GRUPA) for n in os.listdir(os.path.dirname(cale) or "."))
		except OSError:
			orfane = False
		return "fara grupe" if orfane else ""
	if marcaje >= 2 and grupe and not canale and not despartite and numite:
		return "marcajele surselor mutate sus"
	if grupe and not cu_nume:
		return "grupele fara nume"
	if grupe and nume is not None and nume != I.NUME_RADACINA:
		return "alt nume al radacinii"
	return ""


def pazaListei():
	"""From the one-minute clock, on the enigma2 thread, only while the IPTV root is still in the list: its removal is the
	user's choice (STL1612A). A root that is still linked but was rewritten by a PC editor is not a removal: dreamboxEDIT throws
	away every group row, E-Channelizer moves the source markers and drops the group names (EDC1312A). The groups are still on
	disk, so the root is written again (LOT2212F). -> "refacere", "legare" or "" (nothing to do, or wait)."""
	global _de_incarcat
	if not I.areSurse() or not _inLista() or _listaInLucru():
		return ""
	with _lacat:
		if _in_lucru is not None or _coada or _de_incarcat:
			return ""
	radacina = os.path.join(I.DIRECTOR, I.BUCHET_RADACINA)
	try:
		if time.time() - os.stat(os.path.join(I.DIRECTOR, "bouquets.tv")).st_mtime < LINISTE_S:
			return ""
		curatat = I.curataDescriereaIndexului()
		stricata = radacinaStricata(radacina)
		if not stricata:
			_paza.clear()
		elif time.time() - os.stat(radacina).st_mtime >= LINISTE_S and _paza.get("incercari", 0) < MAX_INCERCARI:
			_paza["incercari"] = _paza.get("incercari", 0) + 1
			_jurnal("radacina IPTV rescrisa de un editor de pe PC (%s): buchetele refacute din disc" % stricata)
			cere(_REFACERE)
			return "refacere"
		if curatat:
			with _lacat:
				_de_incarcat = True
			_pornesteCeasul()
			return "legare"
	except OSError:
		pass
	return ""


def porneste():
	"""Bouquet memory; with sources, and local address and daily clock."""
	global _ceas_zilnic, _pornit, _surse_prezente
	_pornesteCeasulSurse()
	_pornit = time.monotonic()
	I.pornesteMemoriaOm()
	C.pornestePiconuri()
	try:
		I.scoateSetarileVechi()
	except Exception as e:
		_jurnal("setarile vechi: %s" % type(e).__name__)
	# Addresses put by person in /etc/enigma2/iptv.txt (via FTP) are taken automatically, even when there is no source yet.
	try:
		from Components import HdsIptvFisier
		HdsIptvFisier.porneste()
	except Exception as e:
		_jurnal("fisierul cu adrese: %s" % type(e).__name__)
	if not I.areSurse(verifica=True):
		return
	try:
		I.reparaDrepturi()
	except OSError as e:
		_jurnal("drepturile dosarului: %s" % type(e).__name__)
	from Components import HdsIptvAdrese
	HdsIptvAdrese.porneste()
	_pornesteCeasul()
	pornesteCeasulZilnic()
	_surse_prezente = True
	# After plugins (mytest.py reads them before): ServiceApp loaded or not, Stalker portal player from bouquets.
	playerePortaluriSchimbate()


def _verificaSurse():
	"""Detects and adds a file from an external source after booting without sources."""
	I.verificaSurseFundal()
	_aplicaPrezentaSurse()


def _aplicaPrezentaSurse():
	global _surse_prezente
	prezente = I.areSurse()
	if prezente and not _surse_prezente:
		try:
			from Components import HdsIptvAdrese
			HdsIptvAdrese.porneste()
			_pornesteCeasul()
			pornesteCeasulZilnic()
		except Exception as e:
			_jurnal("prezenta surselor: %s" % type(e).__name__)
			return
	_surse_prezente = prezente


def _pornesteCeasulSurse():
	global _ceas_surse
	if _ceas_surse is not None:
		return
	try:
		from enigma import eTimer
	except ImportError:
		return
	_ceas_surse = eTimer()
	_ceas_surse.callback.append(_verificaSurse)
	_ceas_surse.start(30000, False)


def pornesteCeasulZilnic():
	global _ceas_zilnic
	if _ceas_zilnic is not None:
		return
	try:
		from enigma import eTimer
	except ImportError:
		return
	_ceas_zilnic = eTimer()
	_ceas_zilnic.callback.append(_zilnic)
	_ceas_zilnic.start(PAS_S * 1000, False)
