# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsIptvSurse: the user's internet TV sources (playlist M3U, Xtream account, Stalker portal, demo list), their
# channels, and the bouquets from which the channel list shows them. Same logic for the TV screen
# (Screens/IptvSetup.py) and for the /iptv web page (HdsWebControl/internet_web.py). The image is only a client: the user
# puts in their own account, from their provider; there is no list of providers, portals, or accounts here.
#
# WHERE DATA STAYS
#   /etc/enigma2/hds_iptv/ folder 0700 surse.json
#     0600: sources, with their addresses and passwords (only here, not in settings) channels-<source>.json
#     0600: source channels, [key, name, group, address]; address may have password in it /etc/enigma2/userbouquet.hdsiptv.tv
#   'IPTV' root (linked from bouquets.tv, so the core loads it) /etc/enigma2/subbouquet.hdsiptv_*.tv one
#   provider group each. The name with 'iptv' is intentional:
# Components/HdsAsistentaBroker.LOCURI_OPRITE closes it for Support. Copying settings takes the folder with all
# etc/enigma2, with its permissions, and puts it on another receiver: the subscription is the
# user's, not the device's.
#
# BOUQUETS HAVE NO PASSWORDS. A channel in a bouquet looks like
#   this: 4097:0:1:SID:TSID:ONID:NS:0:0:0:http%3a//127.0.0.1%3a8897/tv/<source>/<key>: The
# stream is brought at startup by Components/HdsIptvAdrese.py, only on 127.0.0.1, with the required headers. This way the
# password doesn't end up in bouquets, in lastservice, in history, in eServiceMP3::playbin URIs, or in sent copies, and a channel put
# by the user in Favorites remains valid when the provider rebuilds their list: <source> doesn't change with the password, and <key> is
# the provider's identifier (Xtream stream_id, Stalker id, M3U tvg-id and name). SID, TSID, ONID, and NS come from the same two
# values, so they are the same at any rebuild and can carry EPG without changing favorites.
#
# The file imports nothing from enigma2 on load: PC tests use it as is.

import hashlib
import builtins
import json
import os
import re
import sys
import threading
import time
import zlib

try:
	from urllib.parse import urlsplit, parse_qs, unquote
except ImportError:  # Python 2
	from urlparse import urlsplit, parse_qs

DIRECTOR = "/etc/enigma2"
DOSAR = "/etc/enigma2/hds_iptv"
PORT = 8897
MARCAJ_CALE = "127.0.0.1:%d/tv/" % PORT      # a piece of the path of any channel here (IPTV label, search)
BUCHET_RADACINA = "userbouquet.hdsiptv.tv"
PREFIX_GRUPA = "subbouquet.hdsiptv_"
NUME_RADACINA = "IPTV"

MAX_SURSE = 300          # DX15: measured on PC with 20, 100, and 300
MAX_CANALE = 30000       # per source: a larger bouquet would take too long to reload
MAX_GRUPE = 1000
MAX_NUME = 100
MAX_TEXT = 512
MAX_ADRESA = 2048
LUNGIME_RAND = 250       # bytes per bouquet row: core reads with a 256 buffer

FELURI = ("m3u", "xtream", "stalker", "demo")
# 0.7.7 (FLM; Eduard 16.11 09:28 and 11:01): types whose movies (and series) do not stay in the channel list, but in the IPTV application,
# under their source (Screens/IptvSetup.IptvCont), and in 'Movies and series' (Components/HdsVod._CLASE, same keys): Xtream account
# (read from provider on demand) and playlist (filme-<source>.json, written when reading the list). VOD0112A (after support AS346,
# 01.12.2026): and Stalker portal, whose movies and series are requested by Components/HdsVodStalker, under the HdsVod.idStalker ID.
FELURI_CATALOG = ("xtream", "m3u", "stalker")

SCHEME_SURSA = ("http", "https")
SCHEME_FLUX = ("http", "https", "rtsp", "rtmp", "mms", "udp")
SCHEME_REDIRECT = ("http", "https")           # only from here can an HTTP redirect be followed
RADACINI_STICK = ("/media/", "/mnt/", "/autofs/", "/hdd/")
EXTENSII_LISTA = (".m3u", ".m3u8", ".tv")   # .tv: an Enigma2 list from the provider
# Channel lists placed via FTP (Components/HdsIptvFisier, CRF, forum 1274): only .m3u / .m3u8 files placed directly in these
# folders (without .tv: receiver bouquets stay in /etc/enigma2) and in the copies folder, FOLDER/lists/ (copies from /tmp and web).
LOCURI_LISTE_FTP = ("/etc/enigma2/",)
SUBDOSAR_LISTE = "liste"
EXTENSII_PLAYLIST = (".m3u", ".m3u8")

_MAC = re.compile(r"[0-9A-Fa-f]{12}\Z")
_GAZDA = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9\-.]{0,251}[A-Za-z0-9])?$")
_CHEIE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
_ID_SURSA = re.compile(r"^[0-9a-f]{8}$")
_CHEIE_FILM = re.compile(r"^[ve][0-9]{1,12}\.[A-Za-z0-9]{1,5}$")   # Xtream movies and episodes (HdsIptvClient.xtreamAdresa)

_LACAT = threading.RLock()
_stare_piconuri = {}
_versiune_piconuri = 0

# Separate from _LOCK: a slow write does not hold up the interface tick.
_lacat_prezenta_surse = threading.Lock()
_prezenta_surse = (None, False)
_versiune_prezenta_surse = 0
_verificare_surse = None


def _incepePrezentaSurse():
	global _versiune_prezenta_surse
	with _lacat_prezenta_surse:
		_versiune_prezenta_surse += 1
		return (_caleSurse(), _versiune_prezenta_surse)


def _publicaPrezentaSurse(cale, exista, configurat):
	"""Keep the file-presence check separate from the menu's count of usable sources."""
	global _prezenta_surse
	info = getattr(sys.modules.get("Components.SystemInfo"), "SystemInfo", None)
	if info is not None:
		if configurat is not None:
			info["HdsIptvConfigurat"] = configurat
		elif not exista or _prezenta_surse != (cale, exista):
			# A periodic stat must not override a known empty source list.
			info["HdsIptvConfigurat"] = exista
	_prezenta_surse = (cale, exista)


def _retinePrezentaSurse(cerere, exista, configurat=None):
	with _lacat_prezenta_surse:
		if cerere == (_caleSurse(), _versiune_prezenta_surse):
			_publicaPrezentaSurse(cerere[0], exista, configurat)


def _actualizeazaPrezentaSurse(exista, configurat=None):
	# Invalidate reads started before the write.
	global _versiune_prezenta_surse
	with _lacat_prezenta_surse:
		_versiune_prezenta_surse += 1
		_publicaPrezentaSurse(_caleSurse(), exista, configurat)


def verificaSurseFundal():
	"""A single background state, requested by the rare clock, never by the IPTV tick."""
	global _verificare_surse, _versiune_prezenta_surse
	with _lacat_prezenta_surse:
		if _verificare_surse is not None:
			return
		_versiune_prezenta_surse += 1
		cerere = (_caleSurse(), _versiune_prezenta_surse)
		_verificare_surse = cerere

	def verifica():
		global _verificare_surse
		try:
			exista = os.path.isfile(cerere[0])
			_retinePrezentaSurse(cerere, exista)
		finally:
			with _lacat_prezenta_surse:
				_verificare_surse = None

	try:
		# We do not wait for the internal Thread.start event on the interface thread.
		import _thread
		_thread.start_new_thread(verifica, ())
	except Exception:
		with _lacat_prezenta_surse:
			_verificare_surse = None


def _starePiconuri(surse):
	# Permissions only, no addresses or account data.
	return {s["id"]: (s.get("piconuri") is True, playerSursa(s), tuple(s.get("ascunse") or ()))
		for s in surse if s.get("id")}


def incarcaStarePiconuri():
	"""At thread startup: disk is read without the settings lock.
	A concurrent save has priority over the snapshot read from disk."""
	global _stare_piconuri
	with _LACAT:
		versiune = _versiune_piconuri
	stare = _starePiconuri(citesteSurse())
	with _LACAT:
		if versiune == _versiune_piconuri:
			_stare_piconuri = stare


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: texts are translated upon use."""
	return text


NUME_FEL = {"m3u": N_("Playlist"), "xtream": N_("Cont"), "stalker": N_("Portal"), "demo": N_("Listă demo")}
T_FARA_HTTPS = N_("Legătura cu acest server nu este criptată, fiindcă furnizorul nu are HTTPS.")
T_SURSE_PLINE = N_("Ai %d surse din %d posibile. Șterge una ca să poți adăuga alta.")
T_NECONECTATA = N_("Neconectată")


def textSursePline(traduce=lambda x: x):
	return traduce(T_SURSE_PLINE) % (len(citesteSurse()), MAX_SURSE)


def areCatalog(p):
	"""The source (or its public row) has its movies and series in 'Movies and series'."""
	return (p or {}).get("fel") in FELURI_CATALOG


def numeSursa(s):
	"""The displayed name of a source: the one written by the user, otherwise the type name, translated (in the bouquet it remains as it was at write time)."""
	nume = numeCurat(s.get("nume"))
	if nume:
		return nume
	text = NUME_FEL.get(s.get("fel"), NUME_RADACINA)
	try:
		return _(text)
	except NameError:  # PC tests
		return text


# ------------------------------------------------------------------ files

def _cale(nume):
	return os.path.join(DOSAR, nume)


def _caleSurse():
	return _cale("surse.json")


def _caleCanale(sursa_id):
	return _cale("canale-%s.json" % sursa_id)


def _scrie(cale, octeti, mod, configurat=True):
	"""In one move: .new (settings copy skips it), fsync, permissions, rename. Permissions are set before writing: the file with
	the password cannot be read by others for even a moment."""
	nou = cale + ".nou"
	fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mod)
	try:
		with os.fdopen(fd, "wb") as f:
			f.write(octeti)
			f.flush()
			os.fsync(f.fileno())
		os.chmod(nou, mod)
		os.replace(nou, cale)
	except Exception:
		try:
			os.unlink(nou)
		except OSError:
			pass
		raise
	if cale == _caleSurse():
		_actualizeazaPrezentaSurse(True, configurat)


def _asiguraDosar():
	if not os.path.isdir(DOSAR):
		os.makedirs(DOSAR, 0o700)
	os.chmod(DOSAR, 0o700)


def reparaDrepturi():
	"""After a restore from a copy, the folder may come as 0755, and on a FAT stick permissions are not preserved: 0700 and 0600, at startup."""
	_asiguraDosar()
	for nume in os.listdir(DOSAR):
		cale = os.path.join(DOSAR, nume)
		if os.path.isfile(cale) and (os.stat(cale).st_mode & 0o777) != 0o600:
			os.chmod(cale, 0o600)


def _sursaAcceptata(s):
	return isinstance(s, dict) and s.get("fel") in FELURI and _ID_SURSA.match(str(s.get("id", "")))


def citesteSurse():
	"""List of sources (dicts with everything in the file, passwords included: not passed on, see public). A file that cannot
	be read returns an empty list."""
	cerere = _incepePrezentaSurse()
	surse = []
	try:
		with open(cerere[0], encoding="utf-8") as f:
			date = json.load(f)
		rez = date.get("surse") if isinstance(date, dict) else None
		if isinstance(rez, list):
			surse = [s for s in rez if _sursaAcceptata(s)]
	except (IOError, OSError, ValueError):
		pass
	finally:
		_retinePrezentaSurse(cerere, os.path.isfile(cerere[0]), bool(surse))
	return surse


def scrieSurse(surse):
	global _stare_piconuri, _versiune_piconuri
	with _LACAT:
		try:
			try:
				with open(_caleSurse(), encoding="utf-8") as f:
					vechi = json.load(f)
			except (IOError, OSError, ValueError):
				vechi = None
			date = dict(vechi) if isinstance(vechi, dict) else {}
			noi = list(surse)
			if isinstance(date.get("surse"), list):
				# Keep rows that the reader does not understand, in their original order.
				for n, s in enumerate(date["surse"]):
					if not _sursaAcceptata(s):
						noi.insert(n, s)
			date["surse"] = noi
			configurat = any(_sursaAcceptata(s) for s in noi)
			# Compare JSON types too: True and 1 are different settings.
			if json.dumps(vechi, sort_keys=True) != json.dumps(date, sort_keys=True):
				_asiguraDosar()
				try:
					continut = json.dumps(date, ensure_ascii=False).encode("utf-8")
				except UnicodeEncodeError:
					# A lone surrogate in a kept unknown field: the ASCII form escapes it
					# and reads back to exactly the same document.
					continut = json.dumps(date).encode("ascii")
				_scrie(_caleSurse(), continut, 0o600, configurat)
			else:
				_actualizeazaPrezentaSurse(True, configurat)
		except Exception:
			_actualizeazaPrezentaSurse(os.path.isfile(_caleSurse()))
			raise
		_stare_piconuri = _starePiconuri(surse)
		_versiune_piconuri += 1


def areSurse(verifica=False):
	"""Presence from memory; verify=True keeps the verification from startup."""
	# At startup we keep the synchronous verification existing before playback.
	if verifica:
		cerere = _incepePrezentaSurse()
		exista = os.path.isfile(cerere[0])
		_retinePrezentaSurse(cerere, exista)
		return exista
	cale, exista = _prezenta_surse
	return cale == _caleSurse() and exista


def sursa(sursa_id, surse=None):
	for s in (surse if surse is not None else citesteSurse()):
		if s.get("id") == sursa_id:
			return s
	return None


def citesteCanale(sursa_id):
	"""[[key, name, group, address], ...], [] without file."""
	versiune = _generatii_epg.get((DOSAR, sursa_id), 0)
	canale = canaleDinOcteti(octetiCanale(sursa_id))
	_retineIdentitatiEpg(sursa_id, canale, versiune)
	return canale


def octetiCanale(sursa_id):
	"""Source channel file, as it is on disk (bytes), or None without file. 0.7.7 (EPG3): the TV guide (HdsIptvEpg) takes
	the list signature from the same bytes it reads from, to keep its channel map while the list does not change."""
	try:
		with open(_caleCanale(sursa_id), "rb") as f:
			return f.read()
	except (IOError, OSError):
		return None


def canaleDinOcteti(octeti):
	"""citesteCanale from octetiCanale's bytes: list, or [] (no file, corrupted file, or anything other than a list)."""
	if octeti is None:
		return []
	try:
		date = json.loads(octeti.decode("utf-8"))
		return date if isinstance(date, list) else []
	except ValueError:
		return []


def scrieCanale(sursa_id, canale):
	with _LACAT:
		_asiguraDosar()
		pastrate = pastreazaIdentitatiEpg(sursa_id, canale, citesteCanale(sursa_id))
		if isinstance(canale, list):
			canale[:] = pastrate
		else:
			canale = pastrate
		_scrie(_caleCanale(sursa_id), json.dumps(canale, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 0o600)
		invalideazaIdentitatiEpg(sursa_id)
		_retineIdentitatiEpg(sursa_id, canale)


# ------------------------------------------------------------------ movies of a playlist (0.7.7, FLM2)
# Eduard 16.11 11:01: movies of a playlist no longer stay in the channel list; they are browsed in the IPTV app, under their source
# (Screens/IptvSetup.IptvCont), and in Movies and series (Components/HdsVod.SursaM3U). Their file, movies-<source>.json, 0600
# (addresses can have password), one movie at a time: [key, name, group, address, meta]; written on the fly, when reading the
# list (HdsIptvClient), without keeping all movies in memory. groups-movies-<source>.json: [[group, how many movies]], in list order.
MAX_FILME_SURSA = 50000      # ~5.5 MB on flash; above the limit the card says how much entered (HdsIptvClient.textTaiate)
EXT_FILM = (".mp4", ".mkv", ".avi", ".mov", ".m4v", ".wmv", ".flv", ".webm")


def eAdresaFilm(adresa):
	"""A movie from a playlist that mixes them: after the end of the address, without parameters."""
	return isinstance(adresa, str) and adresa.split("?", 1)[0].lower().endswith(EXT_FILM)


def _caleFilme(sursa_id):
	return _cale("filme-%s.json" % sursa_id)


def _caleGrupeFilme(sursa_id):
	return _cale("grupe-filme-%s.json" % sursa_id)


class ScriitorFilme(object):
	"""Source movies, written on the fly to filme-<source>.json.new; ready() puts them in place of the old ones, discard() throws them
	away. Without source (PC tests that only read the list) it writes nothing, just counts."""

	def __init__(self, sursa_id=None, maxim=None):
		self.sursa_id = sursa_id
		self.maxim = MAX_FILME_SURSA if maxim is None else maxim
		self.scrise = 0
		self.taiate = 0
		self.grupe = []
		self._n = {}
		self._f = None
		if sursa_id:
			with _LACAT:
				_asiguraDosar()
			self._nou = _caleFilme(sursa_id) + ".nou"
			self._f = os.fdopen(os.open(self._nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8")

	def scrie(self, rand):
		"""row = [key, name, group, address, meta]. -> False when it no longer fits."""
		if self.scrise >= self.maxim:
			self.taiate += 1
			return False
		g = rand[2]
		if g not in self._n:
			self._n[g] = 0
			self.grupe.append(g)
		self._n[g] += 1
		if self._f is not None:
			self._f.write(json.dumps(rand, ensure_ascii=False, separators=(",", ":")) + "\n")
		self.scrise += 1
		return True

	def gata(self):
		if self._f is None:
			return
		self._f.flush()
		os.fsync(self._f.fileno())
		self._f.close()
		self._f = None
		cale = _caleFilme(self.sursa_id)
		if self.scrise:
			os.chmod(self._nou, 0o600)
			os.replace(self._nou, cale)
			_scrie(_caleGrupeFilme(self.sursa_id), json.dumps([[g, self._n[g]] for g in self.grupe], ensure_ascii=False,
				separators=(",", ":")).encode("utf-8"), 0o600)
		else:
			# a list without movies: nothing old remains behind
			for c in (self._nou, cale, _caleGrupeFilme(self.sursa_id)):
				try:
					os.unlink(c)
				except OSError:
					pass

	def renunta(self):
		if self._f is not None:
			self._f.close()
			self._f = None
			try:
				os.unlink(self._nou)
			except OSError:
				pass


def grupeFilme(sursa_id):
	"""[[group, how many movies]] of a playlist, [] without movies."""
	try:
		with open(_caleGrupeFilme(sursa_id), encoding="utf-8") as f:
			date = json.load(f)
		return [g for g in date if isinstance(g, list) and len(g) == 2] if isinstance(date, list) else []
	except (IOError, OSError, ValueError):
		return []


def filmeSursa(sursa_id, grupa=None, maxim=None):
	"""Playlist movies, on the fly (generator), [key, name, group, address, meta]; only those from `grupa`, if given."""
	try:
		f = open(_caleFilme(sursa_id), encoding="utf-8")
	except (IOError, OSError):
		return
	n = 0
	with f:
		for rand in f:
			try:
				r = json.loads(rand)
			except ValueError:
				continue
			if not isinstance(r, list) or len(r) < 4 or (grupa is not None and r[2] != grupa):
				continue
			yield r
			n += 1
			if maxim and n >= maxim:
				return


_filmGasit = {}


def filmDupaCheie(sursa_id, cheie):
	"""The row of a playlist movie (relay, at startup; movie page), or None. Remembered by file."""
	try:
		st = os.stat(_caleFilme(sursa_id))
	except OSError:
		return None
	semn = (sursa_id, cheie, st.st_mtime_ns, st.st_size)
	if semn in _filmGasit:
		return _filmGasit[semn]
	inceput = '["%s",' % cheie
	rez = None
	try:
		with open(_caleFilme(sursa_id), encoding="utf-8") as f:
			for rand in f:
				if rand.startswith(inceput):
					try:
						rez = json.loads(rand)
					except ValueError:
						rez = None
					break
	except (IOError, OSError):
		return None
	if len(_filmGasit) > 64:
		_filmGasit.clear()
	_filmGasit[semn] = rez
	return rez


def areFilme(s):
	"""A playlist with movies (an os.stat): Movies row in the IPTV app and source in Movies and series."""
	return s.get("fel") == "m3u" and os.path.isfile(_caleFilme(s.get("id") or ""))


# ------------------------------------------------------------------ IPTV app: channels of a source, by groups (FLM2)

def grupeCanale(s):
	"""Source channel groups as the channel list shows them (without hidden groups, without movies of a source with Movies
	and series, without title rows): [(group, [(key, name, direct address or None)])]. Reads canale-<source>.json: on thread."""
	canale = citesteCanale(s["id"])
	if filmeAfaraDinLista(s):
		canale = [c for c in canale if not _eFilmSursei(c)]
	ascunse = frozenset(s.get("ascunse") or ())
	cu_adrese = s.get("fel") in ("m3u", "demo")
	rez = []
	for nume, lista in _impartePeGrupe(s, canale):
		if eAscunsa(ascunse, nume):
			continue
		randuri = []
		for c in lista:
			if len(c) < 4 or _DESPARTIRE.match(c[1] or ""):
				continue
			directa = adresaDirecta(c[3])[0] if cu_adrese and c[3] else None
			randuri.append((c[0], c[1], directa))
		if randuri:
			rez.append((nume, randuri))
	return rez


def filmeAfaraDinLista(s):
	"""Source movies are not shown in the channel list: never for an Xtream account, for a playlist only when it has the movie file. A
	playlist brought by 0.7.6 or FLM (with movies in canale-<source>.json, without file) keeps them in the list until it is brought after
	update: otherwise they would disappear from both the list and the IPTV application."""
	return s.get("fel") == "xtream" or areFilme(s)


def numarFilme(s):
	"""How many movies the playlist has in their file (from groups-movies-<source>.json, small), 0 without file."""
	if not areFilme(s):
		return 0
	return sum(int(n) for _g, n in grupeFilme(s["id"]) if isinstance(n, int))


def _eFilmSursei(c):
	"""A movie (Xtream v/e or, for a playlist, by address) left in source channels for Favorites (pastreazaDinBuchete)."""
	return bool(c) and isinstance(c[0], str) and (bool(_CHEIE_FILM.match(c[0])) or (len(c) > 3 and eAdresaFilm(c[3])))


# ------------------------------------------------------------------ verifying what the user writes

def textBun(text, maxim=MAX_TEXT):
	"""No control characters, at most `maximum`."""
	return isinstance(text, str) and len(text) <= maxim and not any(ord(c) < 32 or ord(c) == 127 for c in text)


def _fara_spatii(text):
	return not any(c.isspace() for c in text)


def macBun(text):
	return macCurat(text) is not None


def macNouaStalker():
	"""A new address for the form; without saving or connecting to the portal."""
	import secrets
	return "00:1A:79:" + ":".join("%02X" % b for b in secrets.token_bytes(3))


def macReceptor(retea="/sys/class/net"):
	"""Initial value of the new form; not used in portal requests."""
	try:
		placi = sorted(os.listdir(retea))
	except OSError:
		return ""
	for placa in ["eth0"] + [p for p in placi if p not in ("eth0", "lo")]:
		try:
			with open(os.path.join(retea, placa, "address"), encoding="ascii") as f:
				mac = macCurat(f.read(64).strip())
			if mac and mac not in ("00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF"):
				return mac
		except (OSError, UnicodeError):
			pass
	return ""


def macCurat(text):
	"""Only the 12 digits written by the user; common form for saving and protocol."""
	if not isinstance(text, str) or len(text) > 64:
		return None
	text = text.strip().replace(":", "").replace("-", "").replace(".", "")
	if not _MAC.fullmatch(text):
		return None
	return ":".join(text[i:i + 2] for i in range(0, 12, 2)).upper()


def portBun(text):
	text = str(text)
	return text.isdigit() and len(text) <= 5 and 0 < int(text) <= 65535


def desparteServer(text):
	"""What the user wrote to the server: 'host', 'host:port' or 'http(s)://host[:port][/path]'. -> (scheme or "", host, port or
	"", path) or None if invalid. Without user and password in the address."""
	text = (text or "").strip()
	if not text or not textBun(text) or not _fara_spatii(text):
		return None
	schema = ""
	if "://" in text:
		schema, text = text.split("://", 1)
		schema = schema.lower()
		if schema not in SCHEME_SURSA:
			return None
	gazda, _sep, cale = text.partition("/")
	if "@" in gazda:
		return None
	port = ""
	if ":" in gazda:
		gazda, port = gazda.rsplit(":", 1)
		if not portBun(port):
			return None
	if not _GAZDA.match(gazda):
		return None
	return schema, gazda, port, ("/" + cale.rstrip("/")) if cale.rstrip("/") else ""


def adresaListaBuna(text):
	"""Address or path of a playlist: only http, https or an .m3u / .m3u8 file from a stick or disk. -> clean text or
	None."""
	text = (text or "").strip()
	if not text or not textBun(text, MAX_ADRESA) or not _fara_spatii(text.replace(" ", "")):
		return None
	if text.startswith("/"):
		if ".." in text.split("/") or not text.lower().endswith(EXTENSII_LISTA):
			return None
		if text.startswith(RADACINI_STICK):
			return text
		if text.lower().endswith(EXTENSII_PLAYLIST) and os.path.dirname(text) + "/" in locuriListeLocale():
			return text
		return None
	if not _fara_spatii(text):
		return None
	p = _desparteAdresa(text)
	if p is None or p.scheme not in SCHEME_SURSA or not p.hostname:
		return None
	return text


def dosarListe():
	"""Where channel list copies coming from /tmp or the web page reside (CRF, forum 1274)."""
	return DOSAR.rstrip("/") + "/" + SUBDOSAR_LISTE


def locuriListeLocale():
	"""Folders in the receiver memory from which a channel list can be read (each with / at the end)."""
	return tuple(LOCURI_LISTE_FTP) + (dosarListe().rstrip("/") + "/",)


def _desparteAdresa(text):
	try:
		p = urlsplit(text)
		p.port  # raise ValueError on a wrong port
		return p
	except ValueError:
		return None


def fluxBun(adresa):
	"""A stream address from a list (untrusted data): only allowed schemes, no file path, no spaces and control
	characters, with length margin. -> address or None."""
	adresa = (adresa or "").strip()
	if not adresa or len(adresa) > MAX_ADRESA or not textBun(adresa, MAX_ADRESA) or not _fara_spatii(adresa):
		return None
	p = _desparteAdresa(adresa)
	if p is None or p.scheme.lower() not in SCHEME_FLUX or not p.hostname:
		return None
	return adresa


# control characters and HTML markup signs in names: an expression (C) instead of a loop on each letter; a title from a movie
# list passed on an ARMv7 receiver through ~1 ms of Python only here and in _title
_CONTROL_SI_MARCAJ = re.compile(r"[\x00-\x1f\x7f<>]")


def numeCurat(text, implicit=""):
	"""A name from a list (untrusted data): no control characters, no HTML markup signs, shortened by bytes.
	Shown as plain text, on TV and web page."""
	text = " ".join(_CONTROL_SI_MARCAJ.sub(" ", str(text or "")).split())
	octeti = text.encode("utf-8")[:MAX_NUME]
	text = octeti.decode("utf-8", "ignore").strip()
	return text or implicit


def gazdaAdresei(adresa):
	"""What can be shown from an address: only host, without path and parameters (password might be there)."""
	if (adresa or "").startswith("/"):
		return adresa
	p = _desparteAdresa(adresa or "")
	return p.hostname if p is not None and p.hostname else ""


def fluxCriptat(adresa):
	return (adresa or "").lower().startswith("https://")


# ------------------------------------------------------------------ identifiers and references

def identitatePlaylist(adresa):
	p = _desparteAdresa(adresa or "")
	if p is None:
		return adresa or "", ""
	q = parse_qs(p.query)
	u = (q.get("username") or q.get("user") or [p.username or ""])[0]
	cale = p.path
	parti = cale.strip("/").split("/")
	if not u and len(parti) >= 3 and parti[0].lower() in ("playlist", "get", "m3u", "live", "movie", "series"):
		u = unquote(parti[1])
		cale = "/" + parti[0]
	# With known user, password and path do not define the subscription.
	return ((p.hostname or "").lower() + (":%d" % p.port if p.port else "") + ("" if u else cale), u)


def _amprentaPlaylist(adresa):
	return hashlib.sha256(repr(identitatePlaylist(adresa)).encode("utf-8")).hexdigest()


def _identitatiPlaylist():
	try:
		with open(_cale("identitati.json"), "rb") as f:
			date = json.loads(f.read(128 * 1024))
		return {k: v for k, v in date.items() if re.fullmatch(r"[0-9a-f]{64}", k) and _ID_SURSA.fullmatch(str(v))} if isinstance(date, dict) else {}
	except (OSError, ValueError, TypeError):
		return {}


def _tineIdentitate(s):
	if s.get("fel") not in ("m3u", "stalker"):
		return
	date = _identitatiPlaylist()
	k = _amprentaStalker(s.get("portal"), s.get("mac")) if s.get("fel") == "stalker" else _amprentaPlaylist(s.get("adresa") or "")
	if date.get(k) == s["id"]:
		return
	date.pop(k, None)
	date[k] = s["id"]
	while len(date) > 1024:
		del date[next(iter(date))]
	# LOT2212Q: only a memory of the names of sources; a full disk must not stop the deletion of a source, which makes room
	try:
		_asiguraDosar()
		_scrie(_cale("identitati.json"), json.dumps(date).encode("utf-8"), 0o600)
	except OSError as e:
		print("[HdsIptvSurse] identitati: %s" % e)


def fisierMultiStalker():
	"""Only check availability here. The import worker reads the file on request."""
	cale = os.path.join(DIRECTOR, "MultiStalkerPro.json")
	return cale if os.path.isfile(cale) and not os.path.islink(cale) else None


def identitatePortal(portal):
	d = desparteServer(portal)
	if not d:
		return None
	schema = d[0] or "http"
	return schema, d[1].lower(), d[2] or ("443" if schema == "https" else "80"), d[3]


def _amprentaStalker(portal, mac):
	return hashlib.sha256(repr(("stalker", identitatePortal(portal), macCurat(mac))).encode("utf-8")).hexdigest()


def idSursa(fel, adresa, utilizator=""):
	"""Stable source identifier: the same account has the same id even after deletion and re-addition or after a changed password, so
	channels in Favorites remain. In a playlist, the password in the address is not included in the calculation."""
	baza = adresa or ""
	if fel == "m3u" and not baza.startswith("/"):
		baza, utilizator = identitatePlaylist(baza)
	elif fel in ("xtream", "stalker"):
		d = desparteServer(baza)
		if d is not None:
			baza = "%s:%s%s" % (d[1].lower(), d[2], d[3])
	text = "%s|%s|%s" % (fel, baza, utilizator)
	return hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]


def cheieDinNume(tvg_id, nume, vazute):
	"""Key of a channel without numeric identifier (M3U): from tvg-id and name, not from address (address has password and can
	change). The same name multiple times receives -2, -3 in the order of the list."""
	baza = hashlib.sha1(("%s|%s" % (tvg_id or "", (nume or "").lower())).encode("utf-8")).hexdigest()[:12]
	n = vazute.get(baza, 0) + 1
	vazute[baza] = n
	return baza if n == 1 else "%s-%d" % (baza, n)


def cheieBuna(cheie):
	return bool(_CHEIE.match(cheie or "")) and ".." not in cheie


def caleCanal(sursa_id, cheie):
	return "http://%s%s/%s" % (MARCAJ_CALE, sursa_id, cheie)


def e_cale_iptv(cale):
	"""Path or reference (as text, and encoded) of a channel here."""
	if not cale:
		return False
	return MARCAJ_CALE in cale.replace("%3a", ":").replace("%3A", ":")


_CALE_CANAL = re.compile(r"127\.0\.0\.1:%d/tv/([0-9a-f]{8})/([A-Za-z0-9_.\-]{1,64})" % PORT)


def desparteCale(cale):
	"""(source, key) from the path or reference of a channel here, otherwise (None, None)."""
	m = _CALE_CANAL.search((cale or "").replace("%3a", ":").replace("%3A", ":"))
	return m.groups() if m else (None, None)


# ':' '%' and control characters (under 32) as %xx, the rest the same. 0.7.7 (EPG3): with str.translate instead of a Python
# loop on each letter: refCanal is called once per channel for the TV guide map (HdsIptvEpg) and for writing bouquets; on a
# Viper 4K, the map of 29.000 channels drops from 5,7 s to 4,2 s of processor. Same text, letter by letter.
_CODARE = dict((i, "%%%02x" % i) for i in range(32))
_CODARE[ord(":")] = "%3a"
_CODARE[ord("%")] = "%25"


def _codeaza(text):
	return text.translate(_CODARE)


def _numereStabile(sursa_id, cheie):
	"""(SID, TSID, ONID, NS): from source and key, the same at any rebuild. NS has 0xFFFE in the top part, the 'IPTV' place from the
	list on satellites (Screens/ChannelSelection.HDS_POZ_IPTV)."""
	h = zlib.crc32(("%s/%s" % (sursa_id, cheie)).encode("utf-8")) & 0xFFFFFFFF
	s = int(sursa_id[:8], 16)
	return (h & 0xFFFF) or 1, (h >> 16) or 1, (s & 0xFFFF) or 1, 0xFFFE0000 | ((s >> 16) & 0xFFFF)


def identitateEpg(ref):
	"""Native importable header, without address/name; None for defective references or without identity."""
	if not isinstance(ref, str):
		return None
	p = ref.split(":", 10)
	if len(p) != 11 or p[0] not in ("1", "4097", "5001", "5002") or p[1] != "0":
		return None
	try:
		if any(not re.fullmatch(r"[0-9a-fA-F]{1,8}", x) for x in p[2:10]):
			return None
		v = [int(x, 16) for x in p[2:10]]
		if not v[1] or not (v[2] or v[3]) or any(x > 65535 for x in v[:4]):
			return None
	except ValueError:
		return None
	return "1:0:" + ":".join("%X" % x for x in v) + ":"


def numeEpg(nume):
	"""Backup key, used only between channels of the same source."""
	import unicodedata
	t = unicodedata.normalize("NFKD", str(nume or "")[:256]).encode("ascii", "ignore").decode("ascii").casefold()
	t = re.sub(r"\b(?:sd|hd|fhd|uhd|4k|8k|hevc|h264|h265)\b", " ", t)
	return re.sub(r"[^a-z0-9]", "", t)


def pastreazaIdentitatiEpg(sursa_id, canale, vechi=()):
	"""Rebuild of the same source: explicit ID, existing key, then unambiguous name.

	Does not use other sources, URLs, or row position as identity. A valid native
	identity received now has priority. Does not modify the received list.
	"""
	def meta(c):
		return c[4] if len(c) > 4 and isinstance(c[4], dict) else {}
	def tvg(c):
		v = meta(c).get("tvg_id")
		return v.strip() if isinstance(v, str) else ""
	def index(lista, functie):
		rez = {}
		for c in lista:
			k = functie(c)
			if k:
				rez.setdefault(k, []).append(c)
		return rez
	valide = [c for c in vechi if isinstance(c, (list, tuple)) and len(c) >= 4 and cheieBuna(c[0])
		and meta(c).get("epg_sursa", sursa_id) == sursa_id]
	noi = [c for c in canale if isinstance(c, (list, tuple)) and len(c) >= 4]
	ind = [index(valide, f) for f in (tvg, lambda c: c[0], lambda c: numeEpg(c[1]))]
	counts = [index(noi, f) for f in (tvg, lambda c: c[0], lambda c: numeEpg(c[1]))]
	rez = []
	for c in canale:
		if not isinstance(c, (list, tuple)) or len(c) < 4:
			rez.append(c)
			continue
		r, m = list(c), dict(meta(c))
		ref = identitateEpg(m.get("epg_ref"))
		ales = None
		for i, k in enumerate((tvg(c), c[0], numeEpg(c[1]))):
			if not k:
				continue
			candidati = ind[i].get(k, [])
			if candidati:
				if len(candidati) == 1 and len(counts[i].get(k, [])) == 1:
					posibil = candidati[0]
					if not tvg(c) or not tvg(posibil) or tvg(c) == tvg(posibil):
						ales = posibil
				break
		if ales is not None:
			anterior = identitateEpg(meta(ales).get("epg_ref"))
			if not ref or ref == anterior:
				# The old key must remain free in the new list as well.
				if ales[0] == c[0] or ales[0] not in counts[1]:
					r[0] = ales[0]
					ref = ref or anterior
					if not tvg(c) and tvg(ales):
						m["tvg_id"] = tvg(ales)
		if ref:
			m.update(epg_ref=ref, epg_sursa=sursa_id)
		if m:
			if len(r) < 5:
				r.append(m)
			else:
				r[4] = m
		rez.append(r)
	return rez


_identitati_epg = {}
_generatii_epg = {}
_lacat_identitati_epg = threading.Lock()


def invalideazaIdentitatiEpg(sursa_id):
	k = (DOSAR, sursa_id)
	with _lacat_identitati_epg:
		_generatii_epg[k] = _generatii_epg.get(k, 0) + 1
		_identitati_epg.pop(k, None)


def _retineIdentitatiEpg(sursa_id, canale, versiune=None):
	refs = {}
	for c in canale:
		if isinstance(c, (list, tuple)) and len(c) > 4 and isinstance(c[4], dict):
			ref = identitateEpg(c[4].get("epg_ref"))
			if ref:
				refs[c[0]] = ref
	k = (DOSAR, sursa_id)
	with _lacat_identitati_epg:
		if versiune is None or versiune == _generatii_epg.get(k, 0):
			_identitati_epg[k] = refs


def _identitateCanal(sursa_id, cheie, meta=None):
	if meta is not None:
		return identitateEpg(meta.get("epg_ref"))
	if (DOSAR, sursa_id) not in _identitati_epg:
		citesteCanale(sursa_id)
	return _identitati_epg.get((DOSAR, sursa_id), {}).get(cheie)


def numereCanal(sursa_id, cheie):
	"""Native identity kept on import, otherwise stable own identifiers."""
	ref = _identitateCanal(sursa_id, cheie)
	return tuple(int(x, 16) for x in ref.split(":")[3:7]) if ref else _numereStabile(sursa_id, cheie)


def refaceBuchetEpg(text, sursa_id, cunoscute):
	"""Pure adapter for an external manufacturer; the caller establishes the bouquet origin.

	known: dictionaries with tvg_id, name/alias and optional epg_ref, from the same source.
	Returns (text, {tvg_id: [integer references]}). Does not read/write files.
	"""
	from Components.HdsIptvClient import citesteBuchet
	if not isinstance(sursa_id, str) or not _ID_SURSA.fullmatch(sursa_id):
		return text, {}
	alias = {}
	for c in cunoscute:
		if c.get("epg_sursa", sursa_id) != sursa_id or not c.get("tvg_id"):
			continue
		for n in [c.get("nume", "")] + list(c.get("alias", ())):
			k = numeEpg(n)
			if k:
				alias.setdefault(k, {})[c["tvg_id"]] = c
	linii, gasite = text.splitlines(keepends=True), {}
	for i, linie in enumerate(linii):
		if not linie.startswith("#SERVICE "):
			continue
		fragment = linie + (linii[i + 1] if i + 1 < len(linii) and linii[i + 1].startswith("#DESCRIPTION ") else "")
		canale = citesteBuchet(fragment)[0]
		if not canale:
			continue
		candidati = alias.get(numeEpg(canale[0]["nume"]), {})
		if len(candidati) != 1:
			continue
		c = next(iter(candidati.values()))
		ref = linie[9:].rstrip("\r\n")
		p = ref.split(":", 10)
		# A defective reference is not the same thing as a repairable zero identity.
		if len(p) != 11 or p[0] not in PLAYERE or p[1] != "0" or any(not re.fullmatch(r"[0-9a-fA-F]{1,8}", x) for x in p[2:10]):
			continue
		if not identitateEpg(ref):
			if int(p[4], 16) or int(p[5], 16):
				continue
			ident = identitateEpg(c.get("epg_ref"))
			if ident is None:
				ident = "1:0:1:%X:%X:%X:%X:0:0:0:" % _numereStabile(sursa_id, c["tvg_id"])
			p[2:7] = ident.split(":")[2:7]
			ref = ":".join(p)
			linii[i] = "#SERVICE " + ref + linie[len(linie.rstrip("\r\n")):]
		gasite.setdefault(c["tvg_id"], []).append(ref)
	return "".join(linii), gasite


PLAYERE = ("4097", "5001", "5002")


def playerSursa(s):
	player = str((s or {}).get("player", "4097"))
	return player if player in PLAYERE else "4097"


# VOD0112A (support AS346, 01.12.2026, SF8008 0.8.0): for a Stalker portal, the server closed the live stream at ~35 s; via 4097
# (servicemp3) a channel had 29 stops in 5 minutes, via 5002 (exteplayer3, ServiceApp) another channel had none in 75 s, even though the
# relay received the end of the stream there too. With "Stalker portals via 5002 player" set to Yes (factory default), channels of a
# portal remaining on 4097 enter bouquets on 5002 while ServiceApp is loaded; without it, or with another player chosen at the source,
# as before. Bouquets are rewritten when the option changes and at interface startup, if ServiceApp has arrived or left
# (HdsIptvLucru.verificaPlayerePortaluri, after the player found right in the bouquets: playerInBuchete; surse.json remains unchanged).
MODULE_SERVICEAPP = ("Plugins.SystemPlugins.ServiceApp.serviceapp", "serviceapp")


def serviceAppPornit():
	"""ServiceApp is loaded in the current interface (5001 and 5002 have something to play them): its native module (serviceapp.so, PyInit_serviceapp)
	is among the Python modules, under the name in the package or under any other name ending in "serviceapp". Memory only, no disk."""
	if any(sys.modules.get(n) is not None for n in MODULE_SERVICEAPP):
		return True
	return any(m is not None and (n == "serviceapp" or n.endswith(".serviceapp")) for n, m in list(sys.modules.items()))


def _optiuneStalker5002():
	try:
		from Components.config import config
		return bool(config.usage.hds_iptv_stalker_5002.value)
	except Exception:
		return False        # no setting (PC tests): as before


def playerBuchet(s):
	"""The player of source channels in bouquets and at startup from the IPTV application: the one chosen at the source (playerSursa), and for a Stalker
	portal remaining on 4097, 5002 when the option is Yes and ServiceApp is loaded."""
	player = playerSursa(s)
	if player == "4097" and (s or {}).get("fel") == "stalker" and _optiuneStalker5002() and serviceAppPornit():
		return "5002"
	return player


def playerInBuchete(s, director=None):
	"""The player with which source channels are currently written in bouquets: type of the first reference of one of its channels (in its
	groups, then in root, when a single group sits directly there), or None when there is none. Reads only file headers."""
	semn = "/tv/%s/" % s.get("id", "")
	fisiere = [g[0] for g in s.get("grupe_lista") or [] if isinstance(g, list) and g and isinstance(g[0], str)] + [BUCHET_RADACINA]
	for fisier in fisiere:
		if "/" in fisier or fisier.startswith("."):
			continue
		try:
			with open(os.path.join(director or DIRECTOR, fisier), encoding="utf-8", errors="replace") as f:
				for _n, rand in zip(range(64), f):
					if rand.startswith("#SERVICE ") and semn in rand:
						return rand[9:].split(":", 1)[0]
		except (IOError, OSError):
			continue
	return None


def refCanal(sursa_id, cheie, adresa_directa=None, player="4097", meta=None):
	"""Channel reference, without name (name is in #DESCRIPTION). adresa_directa: only for a stream that cannot be redirected
	(rtsp, rtmp, mms, udp) and does not have a password in it (adresaDirecta)."""
	ident = _identitateCanal(sursa_id, cheie, meta)
	if ident is None:
		ident = "1:0:1:%X:%X:%X:%X:0:0:0:" % _numereStabile(sursa_id, cheie)
	return playerSursa({"player": player}) + ident[1:] + _codeaza(adresa_directa or caleCanal(sursa_id, cheie)) + ":"


def adresaDirecta(adresa):
	"""Address of a stream that does not pass through redirection: schema other than http(s), no user and no parameters. Anything with
	access data in it does not enter the bouquet. -> (address or None, the stream can be used)."""
	p = _desparteAdresa(adresa)
	if p is None:
		return None, False
	if p.scheme.lower() in SCHEME_REDIRECT:
		return None, True
	if p.username or p.password or p.query:
		return None, False
	return adresa, True


def _rand(ref, nume):
	return "#SERVICE %s\r\n#DESCRIPTION %s\r\n" % (ref, nume)


def _refGrupa(fisier):
	return '1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet' % fisier


def refRadacina():
	"""'IPTV' folder in the satellite list, same as the row in bouquets.tv."""
	return _refGrupa(BUCHET_RADACINA)


def _refMarcaj(n):
	return "1:64:%X:0:0:0:0:0:0:0::" % n


def _fisierGrupa(sursa_id, grupa):
	return "%s%s_%08x.tv" % (PREFIX_GRUPA, sursa_id, zlib.crc32(grupa.encode("utf-8")) & 0xFFFFFFFF)


# ------------------------------------------------------------------ which groups are
# visible as ["hidden"]: names of hidden groups and "country:<PREFIX>" for an entire country (includes its new groups). The list of all
# groups, including hidden and truncated ones, is in a small separate file (groups-<source>.json): the user has a choice.

MAX_CATALOG = 5000
PREFIX_TARA = "tara:"
T_GRUPE_GHID = N_("Bifă = se vede în lista de canale. Canalele puse în Favorite merg în continuare.")
T_GRUPE_TAIATE = N_("Se văd %(vazute)d din %(toate)d de canale. Ascunde ce nu vrei, ca să încapă restul.")
T_GRUPE_N = N_("%d grupe")
T_GRUPE_PARTE = N_("o parte ascunse")
_PREFIX_GRUPA = re.compile(r"^[^0-9A-Za-z]*(?:([A-Za-z]{2,3})\s*[|:\-\u2013\u2014\]\)\u258e\u2503\u2502#/]+|([A-Za-z]{4,6})\s*[|\u258e\u2503\u2502]+)\s*\S")
_DESPARTIRE = re.compile(r"^\s*[#=*~_\-]{3,}")  # #### CHANNELS 4K ####: for providers this is a title row, not a channel.


def prefixGrupa(nume):
	"""RO from 'RO| Sport', 'RO: Sport', '[RO] Sport', 'RO - Sport', ASIA from 'ASIA| India'; "" when the name does not start like this."""
	m = _PREFIX_GRUPA.match(nume or "")
	return (m.group(1) or m.group(2)).upper() if m else ""


def eAscunsa(ascunse, nume):
	return bool(ascunse) and (nume in ascunse or (PREFIX_TARA + prefixGrupa(nume)) in ascunse)


def cheiInBuchete(sursa_id):
	"""Channel keys of this source placed by the user in their bouquets (Favorites and others): remain in the source list even when their group is hidden
	or when they no longer fit under the limit, otherwise they no longer start."""
	semn = re.compile(r"8897/tv/%s/([A-Za-z0-9_.\-]{1,64})" % re.escape(sursa_id))
	chei = set()
	try:
		fisiere = os.listdir(DIRECTOR)
	except OSError:
		return chei
	for nume in fisiere:
		if nume.startswith(PREFIX_GRUPA) or nume == BUCHET_RADACINA or not nume.endswith((".tv", ".radio")):
			continue
		try:
			with open(os.path.join(DIRECTOR, nume), encoding="utf-8", errors="replace") as f:
				chei.update(semn.findall(f.read()))
		except (IOError, OSError):
			pass
	return chei


def pastreazaDinBuchete(sursa_id, canale):
	"""Channels from the user's bouquets that are no longer in the new list remain: a shortened list from the server does not ruin their Favorites, and a channel removed by the
	provider says so itself, upon startup, that it is no longer there."""
	lipsa = cheiInBuchete(sursa_id) - set(c[0] for c in canale)
	if lipsa and os.path.isfile(_caleFilme(sursa_id)):
		# 0.7.7 (FLM2): a movie from the Favorites playlist is in the movie file (current address), the old copy is not kept.
		lipsa -= set(r[0] for r in filmeSursa(sursa_id) if r[0] in lipsa)
	if not lipsa:
		return canale
	return canale + [c for c in citesteCanale(sursa_id) if isinstance(c, list) and c and c[0] in lipsa]


class Filtru(object):
	"""What enters from a source's list, while it is being read: remembers all groups, leaves out what is hidden and what no longer fits under the limit, but
	not the channels from the user's bouquets."""

	def __init__(self, s=None):
		s = s or {}
		self.ascunse = frozenset(s.get("ascunse") or ())
		self.favorite = cheiInBuchete(s["id"]) if s.get("id") else frozenset()
		self.implicit = numeSursa(s) if s else ""
		self.grupe = {}
		self.taiate = 0
		# 0.7.7 (BQT, Ozgur email 6514): of those cut, how many are movies (the rest are TV channels), for the card text.
		self.taiate_filme = 0

	def primeste(self, grupa, cheie, plin, film=False):
		"""-> True if, at the current limit (full), the channel (or movie, `film`) enters the list."""
		g = grupa or self.implicit
		n = self.grupe.get(g)
		if n is not None or len(self.grupe) < MAX_CATALOG:
			self.grupe[g] = (n or 0) + 1
		if cheie in self.favorite:
			return True
		if eAscunsa(self.ascunse, g):
			return False
		if plin:
			self.taiate += 1
			if film:
				self.taiate_filme += 1
			return False
		return True

	def catalog(self):
		return [[g, n] for g, n in self.grupe.items()]


def _caleCatalog(sursa_id):
	return _cale("grupe-%s.json" % sursa_id)


def scrieCatalog(sursa_id, catalog):
	with _LACAT:
		_asiguraDosar()
		_scrie(_caleCatalog(sursa_id), json.dumps(catalog, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 0o600)


def citesteCatalog(s):
	"""[[group name, how many channels]], all; for a list brought in before the file existed, the visible groups."""
	try:
		with open(_caleCatalog(s["id"]), encoding="utf-8") as f:
			date = json.load(f)
		if isinstance(date, list):
			return [g for g in date if isinstance(g, list) and len(g) == 2]
	except (IOError, OSError, ValueError):
		pass
	return [[g[1], g[2]] for g in s.get("grupe_lista") or () if len(g) >= 3]


def randuriGrupe(s):
	"""For the Groups screen and web page, countries at the top (a prefix on at least two groups), groups below:
	[{"key", "name", "channels", "groups" (for country), "visible", "partial" (a country with some groups hidden)}]."""
	catalog = citesteCatalog(s)
	ascunse = set(s.get("ascunse") or ())
	tari = {}
	for nume, n in catalog:
		pre = prefixGrupa(nume)
		if pre:
			t = tari.setdefault(pre, [0, 0, 0])
			t[0] += 1
			t[1] += n
			t[2] += 1 if eAscunsa(ascunse, nume) else 0
	rez = []
	for pre, (grupe, canale, ascunse_n) in tari.items():
		if grupe >= 2:
			rez.append({"cheie": PREFIX_TARA + pre, "nume": pre, "canale": canale, "grupe": grupe, "vizibil": ascunse_n < grupe,
				"partial": 0 < ascunse_n < grupe})
	for nume, n in catalog:
		rez.append({"cheie": nume, "nume": nume, "canale": n, "grupe": 0, "vizibil": not eAscunsa(ascunse, nume), "partial": False})
	return rez


def comutaGrupa(ascunse, catalog, cheie):
	"""The new set of hidden ones, after the user changed the row checkmark `cheie` from randuriGrupe."""
	ascunse = set(ascunse or ())
	nume = [g[0] for g in catalog]
	if cheie.startswith(PREFIX_TARA):
		pre = cheie[len(PREFIX_TARA):]
		ale_ei = [n for n in nume if prefixGrupa(n) == pre]
		vizibila = any(not eAscunsa(ascunse, n) for n in ale_ei)
		ascunse.difference_update(ale_ei)
		ascunse.discard(cheie)
		if vizibila:
			ascunse.add(cheie)
		return ascunse
	pre = prefixGrupa(cheie)
	if PREFIX_TARA + pre in ascunse:
		# a group from a hidden country: the country is no longer entirely hidden, its other groups remain hidden.
		ascunse.discard(PREFIX_TARA + pre)
		ascunse.update(n for n in nume if prefixGrupa(n) == pre and n != cheie)
	elif cheie in ascunse:
		ascunse.discard(cheie)
	else:
		ascunse.add(cheie)
	return ascunse


def ascundeTot(catalog):
	return set(g[0] for g in catalog)


# ------------------------------------------------------------------ bouquets

def _randuriGrupa(s, canale, player=None):
	"""Rows of a bouquet and how many channels entered (a row longer than the kernel buffer cannot be read). At Stalker, the fourth
	column is the channel command, not an address. player: playerBuchet(s), calculated once per source."""
	sursa_id = s["id"]
	cu_adrese = s.get("fel") in ("m3u", "demo")
	player = player or playerBuchet(s)
	text = []
	n = 0
	titluri = 0
	for c in canale:
		cheie, nume, _grupa, adresa = c[:4]
		if _DESPARTIRE.match(nume):
			titluri += 1
			text.append(_rand(_refMarcaj(titluri), nume))
			continue
		directa = adresaDirecta(adresa)[0] if cu_adrese and adresa else None
		r = _rand(refCanal(sursa_id, cheie, directa, player=player), nume)
		if max(len(x.encode("utf-8")) for x in r.split("\r\n")) > LUNGIME_RAND:
			continue
		text.append(r)
		n += 1
	return "".join(text), n


def _impartePeGrupe(s, canale):
	"""[(group name, [channels])] in the order of the list. Channels without a group receive the source name."""
	grupe = {}
	ordine = []
	for c in canale:
		g = c[2] or numeSursa(s)
		if g not in grupe:
			if len(grupe) >= MAX_GRUPE:
				g = ordine[-1]
			else:
				grupe[g] = []
				ordine.append(g)
		grupe[g].append(c)
	return [(g, grupe[g]) for g in ordine]


def _scrieDacaAltceva(cale, text):
	"""-> True if it was written. An unchanged bouquet is not touched, so it does not require reloading."""
	octeti = text.encode("utf-8")
	try:
		with open(cale, "rb") as f:
			if f.read() == octeti:
				return False
	except (IOError, OSError):
		pass
	_scrie(cale, octeti, 0o644)
	return True


T_SURSA_LIPSA = N_("Lipsesc datele sursei IPTV. Grupele vechi sunt păstrate. Deschide Meniu > IPTV și adaugă din nou sursa ta; un buchet singur nu conține contul.")


def _grupeFaraSurse(surse):
	"""Reads only our index; orphaned files remain for recovery."""
	cunoscute = {s["id"] for s in surse if os.path.isfile(_caleCanale(s["id"]))}
	try:
		with open(os.path.join(DIRECTOR, BUCHET_RADACINA), encoding="utf-8", errors="replace") as f:
			text = f.read(2 * 1024 * 1024)
	except OSError:
		return []
	rez = []
	for nume in re.findall(r'FROM BOUQUET "(' + re.escape(PREFIX_GRUPA) + r'([0-9a-f]{8})_[0-9a-f]{8}\.tv)"', text):
		fisier, sid = nume
		if sid not in cunoscute and os.path.isfile(os.path.join(DIRECTOR, fisier)) and fisier not in rez:
			rez.append(fisier)
	return rez


def scrisPeCalculator(text):
	"""A bouquet saved by a PC editor. The image, the TV and the web editor end every row with CRLF; dreamboxEDIT and
	E-Channelizer write LF only (real files of two receivers, R/EDT0712A)."""
	return "\r" not in text


def _grupeScoase(surse):
	# A group removed in the bouquet editor stays hidden on the next provider update.
	# A single group may live inside the root itself and never had its own file.
	if not any(len(s.get("grupe_lista") or ()) > 1 for s in surse) and len(surse) < 2:
		return
	try:
		with open(os.path.join(DIRECTOR, BUCHET_RADACINA), encoding="utf-8", errors="replace", newline="") as f:
			text = f.read()
		linked = {line.split('FROM BOUQUET "', 1)[1].split('"', 1)[0] for line in text.split("\n")
			if line.startswith("#SERVICE") and 'FROM BOUQUET "' in line}
		files = set(os.listdir(DIRECTOR))
	except OSError:
		return
	if not linked and scrisPeCalculator(text) and any(n.startswith(PREFIX_GRUPA) for n in files):
		# dreamboxEDIT threw all the group rows away, nobody removed the groups. Hiding them all would leave IPTV empty for
		# good (LOT2212F).
		return
	for s in surse:
		groups = s.get("grupe_lista") or ()
		if len(groups) == 1 and not linked:
			continue
		removed = {g[1] for g in groups if len(g) >= 3 and (g[0] not in linked or g[0] not in files)}
		if removed:
			s["ascunse"] = sorted(removed.union(s.get("ascunse") or ()))


def _grupe4K(surse, afiseaza):
	"""Reconcile the shared scan cache even when no 4K folders will be shown."""
	if os.path.isfile(_cale("4k.json")):
		try:
			from Components import HdsIptv4K
			HdsIptv4K.curataSurse(surse)
			if afiseaza:
				return HdsIptv4K.grupe()
		except Exception as e:
			print("[HdsIptvSurse] grupele 4K: %s" % type(e).__name__)
	return []


def scrieBuchete():
	"""Root and groups, from the channels of all sources. Writes only what changed and deletes groups that are no longer there.
	Does not link or reload anything: that is done by thread enigma2 (leagaIndex, HdsIptvLucru). -> True if something changed. Puts
	its groups (file, name, channels) in each source, read by the channel list."""
	with _LACAT:
		surse = citesteSurse()
		_grupeScoase(surse)
		orfane = _grupeFaraSurse(surse)
		schimbat = False
		pastrate = set(orfane)
		corp = []
		nr_marcaj = 1
		o_singura = False
		for s in surse:
			canale = citesteCanale(s["id"])
			if filmeAfaraDinLista(s):
				# 0.7.7 (FLM): a movie kept for Favorites (pastreazaDinBuchete) remains in the source's channels, but no longer makes a one-row
				# group under 'IPTV' (movies stay in the IPTV application, under their source, and in Movies and series)
				canale = [c for c in canale if not _eFilmSursei(c)]
			ascunse = frozenset(s.get("ascunse") or ())
			grupe = [g for g in _impartePeGrupe(s, canale) if not eAscunsa(ascunse, g[0])]
			o_lista = len(surse) == 1 and len(grupe) == 1
			o_singura = o_singura or o_lista
			if len(surse) > 1 and grupe:
				corp.append(_rand(_refMarcaj(nr_marcaj), numeSursa(s)))
				nr_marcaj += 1
			s["grupe_lista"] = []
			s["canale"] = 0
			player = playerBuchet(s)      # VOD0112A: once per source.
			for nume, lista in grupe:
				text, n = _randuriGrupa(s, lista, player)
				if not n:
					continue
				fisier = _fisierGrupa(s["id"], nume)
				s["grupe_lista"].append([fisier, nume, n])
				s["canale"] += n
				if o_lista:
					corp.append(text)
					continue
				pastrate.add(fisier)
				corp.append(_rand(_refGrupa(fisier), nume))
				if _scrieDacaAltceva(os.path.join(DIRECTOR, fisier), "#NAME %s\r\n%s" % (nume, text)):
					schimbat = True
			del canale, grupe
		# Repair older caches on rebuild. A missing registry may still be recoverable.
		grupe_4k = _grupe4K(surse, corp and not o_singura) if surse else []
		if grupe_4k:
			sus = []
			for fisier, nume, randuri in grupe_4k:
				pastrate.add(fisier)
				sus.append(_rand(_refGrupa(fisier), nume))
				text = "".join(_rand(ref, n) for ref, n in randuri)
				if _scrieDacaAltceva(os.path.join(DIRECTOR, fisier), "#NAME %s\r\n%s" % (nume, text)):
					schimbat = True
			corp = sus + corp
		if orfane:
			corp.append(_rand(_refMarcaj(nr_marcaj), "IPTV: " + getattr(builtins, "_", lambda text: text)(T_SURSA_LIPSA)))
			for fisier in orfane:
				try:
					with open(os.path.join(DIRECTOR, fisier), encoding="utf-8", errors="replace") as f:
						nume = f.readline(512).removeprefix("#NAME ").strip()
				except OSError:
					nume = ""
				corp.append(_rand(_refGrupa(fisier), nume or fisier))
		radacina = os.path.join(DIRECTOR, BUCHET_RADACINA)
		if surse or orfane:
			if _scrieDacaAltceva(radacina, "#NAME %s\r\n%s" % (NUME_RADACINA, "".join(corp))):
				schimbat = True
		elif os.path.isfile(radacina):
			os.unlink(radacina)
			schimbat = True
		try:
			pe_disc = os.listdir(DIRECTOR)
		except OSError:
			pe_disc = []
		for nume in pe_disc:
			if nume.startswith(PREFIX_GRUPA) and nume not in pastrate:
				try:
					os.unlink(os.path.join(DIRECTOR, nume))
					schimbat = True
				except OSError:
					pass
		if surse:
			scrieSurse(surse)
		return schimbat


def leagaIndex():
	"""The root row in bouquets.tv, at the end (user channel numbers do not move), only as long as there are sources; otherwise removed.
	The kernel loads a bouquet only through the index. On the enigma2 thread, just before reloading. -> True if it changed."""
	cale = os.path.join(DIRECTOR, "bouquets.tv")
	rand = "#SERVICE %s\r\n" % refRadacina()
	semn = 'FROM BOUQUET "%s"' % BUCHET_RADACINA
	are = bool(citesteSurse()) or os.path.isfile(os.path.join(DIRECTOR, BUCHET_RADACINA))
	try:
		with open(cale, encoding="utf-8", errors="surrogateescape", newline="") as f:
			text = f.read()
	except (IOError, OSError):
		if not are:
			return False
		text = "#NAME Bouquets (TV)\r\n"
	if are == (semn in text):
		return False
	if are:
		if text and not text.endswith("\n"):
			text += "\r\n"
		text += rand
	else:
		randuri = text.splitlines(True)
		rez = []
		sari = False
		for r in randuri:
			if semn in r:
				sari = True
				continue
			if sari and r.startswith("#DESCRIPTION"):
				sari = False
				continue
			sari = False
			rez.append(r)
		text = "".join(rez)
	_scrie(cale, text.encode("utf-8", "surrogateescape"), 0o644)
	return True


def curataDescriereaIndexului():
	"""EDC1312A-3 (13.12.2026, .133): a #DESCRIPTION right after the IPTV root row in bouquets.tv is not the image's (it writes the
	row without a name). It remains there when another program removes its row with `grep -v` and leaves the name after it (that's
	how "Legal Online TV Channels" remained under IPTV after reinstalling the Legal Online TV package): enigma2 takes it as the name
	of the IPTV folder, and E-Channelizer writes it as the #NAME of the root. It is removed. On the enigma2 thread, from the one-minute
	guard. -> True if it changed (then bouquets are reloaded)."""
	cale = os.path.join(DIRECTOR, "bouquets.tv")
	semn = 'FROM BOUQUET "%s"' % BUCHET_RADACINA
	try:
		with open(cale, encoding="utf-8", errors="surrogateescape", newline="") as f:
			text = f.read()
	except (IOError, OSError):
		return False
	if semn not in text:
		return False
	randuri = text.splitlines(True)
	rez = []
	scos = False
	for i, r in enumerate(randuri):
		if r.startswith("#DESCRIPTION") and i and semn in randuri[i - 1]:
			scos = True
			continue
		rez.append(r)
	if not scos:
		return False
	_scrie(cale, "".join(rez).encode("utf-8", "surrogateescape"), 0o644)
	return True


def radacinaInLista():
	if not os.path.isfile(os.path.join(DIRECTOR, BUCHET_RADACINA)):
		return False
	try:
		with open(os.path.join(DIRECTOR, "bouquets.tv"), "rb") as f:
			key = ('FROM BOUQUET "%s"' % BUCHET_RADACINA).encode()
			return any(line.startswith(b"#SERVICE") and key in line for line in f)
	except OSError:
		return False


def numarCanale(surse=None):
	"""Count only linked services in the satellite list header."""
	if surse is None and not radacinaInLista():
		return 0
	return sum(int(s.get("canale") or 0) for s in (surse if surse is not None else citesteSurse()))


def numarDupaFisier(surse=None):
	"""{group file: how many channels}, for the rows under the header."""
	rez = {}
	for s in (surse if surse is not None else citesteSurse()):
		for g in s.get("grupe_lista") or ():
			try:
				rez[g[0]] = int(g[2])
			except (IndexError, TypeError, ValueError):
				pass
	return rez


inLista = radacinaInLista


def grupeLista(surse=None):
	"""Only identity and name already displayed, without accounts or addresses. On the index reading thread.
	grupe_lista is reused, including the unique list kept directly in the root."""
	surse = surse if surse is not None else citesteSurse()
	rez = []
	for s in surse:
		grupe = s.get("grupe_lista") or ()
		for g in grupe:
			if not isinstance(g, (list, tuple)) or len(g) < 3 or not isinstance(g[0], str):
				continue
			if not g[0].startswith(PREFIX_GRUPA) or "/" in g[0] or "\\" in g[0]:
				continue
			fisier = BUCHET_RADACINA if len(surse) == 1 and len(grupe) == 1 else g[0]
			rez.append((fisier, s["id"], numeSursa(s), numeCurat(g[1])))
	return rez


def semnaturaRadacina():
	"""Changes when 'IPTV' changes: the satellite list is rebuilt then."""
	try:
		st = os.stat(os.path.join(DIRECTOR, BUCHET_RADACINA))
		# Removing the link may leave the original bouquet file untouched.
		index = os.stat(os.path.join(DIRECTOR, "bouquets.tv"))
		return (st.st_mtime_ns, st.st_size, index.st_mtime_ns, index.st_size, index.st_ino)
	except OSError:
		return None


def fisiereGrupe(director=None):
	"""Group files linked from the root, in order (for search)."""
	cale = os.path.join(director or DIRECTOR, BUCHET_RADACINA)
	try:
		with open(cale, encoding="utf-8", errors="replace") as f:
			text = f.read()
	except (IOError, OSError):
		return []
	rez = []
	for rand in text.splitlines():
		if rand.startswith("#SERVICE") and 'FROM BOUQUET "' in rand:
			nume = rand.split('FROM BOUQUET "', 1)[1].split('"', 1)[0]
			if nume.startswith(PREFIX_GRUPA) and "/" not in nume and nume not in rez:
				rez.append(nume)
	return rez


def grupaCanalului(cale):
	"""The group file where the channel is located, or None. Search in files: groups are loaded into the kernel only when they are opened, so
	a search through the channel list would load them all."""
	sid = desparteCale(cale)[0]
	semn = (":%s:" % _codeaza(cale)).encode("utf-8")
	inceput = "%s%s_" % (PREFIX_GRUPA, sid) if sid else PREFIX_GRUPA
	for fisier in fisiereGrupe():
		if fisier.startswith(inceput):
			try:
				with open(os.path.join(DIRECTOR, fisier), "rb") as f:
					if semn in f.read():
						return fisier
			except (IOError, OSError):
				pass
	return None


# ------------------------------------------------------------------ sources

def adaugaSursa(s):
	"""New source or the same one again (same id: new data over the old, e.g., a changed password). -> source, or None when
	the list is full."""
	with _LACAT:
		surse = citesteSurse()
		if s.get("fel") == "m3u":
			for v in surse:
				if v.get("fel") == "m3u" and identitatePlaylist(v.get("adresa")) == identitatePlaylist(s.get("adresa")):
					s = dict(s, id=v["id"])
					break
		_tineIdentitate(s)
		for i, v in enumerate(surse):
			if v.get("id") == s["id"]:
				surse[i] = dict(v, **s)
				scrieSurse(surse)
				return surse[i]
		if len(surse) >= MAX_SURSE:
			return None
		surse.append(s)
		scrieSurse(surse)
		return s


def actualizeazaSursa(sursa_id, **campuri):
	with _LACAT:
		surse = citesteSurse()
		for s in surse:
			if s.get("id") == sursa_id:
				inainte = json.dumps(dict(s, eroare=""), sort_keys=True)
				s.update(campuri)
				_tineIdentitate(s)
				# Clearing a transient playback error alone does not change the saved source.
				if campuri.get("eroare") != "" or inainte != json.dumps(dict(s, eroare=""), sort_keys=True):
					scrieSurse(surse)
				return s
	return None


def stergeSursa(sursa_id):
	"""The source and its channels. Rows placed by the user in their bouquets remain (nothing of theirs is touched). If they add the same account again,
	they work again. -> True if it was there."""
	global _stare_piconuri, _versiune_piconuri
	with _LACAT:
		surse = citesteSurse()
		noi = [s for s in surse if s.get("id") != sursa_id]
		if len(noi) == len(surse):
			return False
		for s in surse:
			if s.get("id") == sursa_id:
				_tineIdentitate(s)
		# Explicitly requested deletion does not leave this source's groups as orphans.
		try:
			for nume in os.listdir(DIRECTOR):
				if nume.startswith(PREFIX_GRUPA + sursa_id + "_") and nume.endswith(".tv"):
					os.unlink(os.path.join(DIRECTOR, nume))
		except OSError:
			pass
		# 0.7.7 (FLM2): and playlist movies (they have addresses, maybe with a password).
		for cale in (_caleCanale(sursa_id), _caleFilme(sursa_id), _caleGrupeFilme(sursa_id)):
			try:
				os.unlink(cale)
			except OSError:
				pass
		if noi:
			scrieSurse(noi)
		else:
			try:
				os.unlink(_caleSurse())
			except OSError:
				_actualizeazaPrezentaSurse(os.path.isfile(_caleSurse()))
			else:
				_actualizeazaPrezentaSurse(False)
		_grupe4K(noi, False)
		_stare_piconuri = _starePiconuri(noi)
		_versiune_piconuri += 1
		return True


def sursaNouaM3U(adresa, nume=""):
	sid = _identitatiPlaylist().get(_amprentaPlaylist(adresa)) or idSursa("m3u", adresa)
	for s in citesteSurse():
		if s.get("fel") == "m3u" and identitatePlaylist(s.get("adresa")) == identitatePlaylist(adresa):
			sid = s["id"]
			break
	return {"id": sid, "fel": "m3u", "adresa": adresa,
		"nume": numeCurat(nume) or numeCurat(os.path.basename(adresa)) if adresa.startswith("/") else numeCurat(nume) or gazdaAdresei(adresa)}


def sursaNouaXtream(server, utilizator, parola, nume=""):
	d = desparteServer(server)
	return {"id": idSursa("xtream", server, utilizator), "fel": "xtream", "server": server, "utilizator": utilizator,
		"parola": parola, "nume": numeCurat(nume) or (d[1] if d else server)}


def sursaNouaStalker(portal, mac, nume=""):
	d = desparteServer(portal)
	mac = macCurat(mac)
	with _LACAT:
		surse = citesteSurse()
		sid = next((s["id"] for s in surse if s.get("fel") == "stalker" and identitatePortal(s.get("portal")) == identitatePortal(portal) and macCurat(s.get("mac")) == mac), None)
		if sid is None:
			sid = _identitatiPlaylist().get(_amprentaStalker(portal, mac)) or idSursa("stalker", portal, mac or "")
			ocupate = {s["id"] for s in surse}
			n = 0
			while sid in ocupate:
				n += 1
				sid = idSursa("stalker", portal, "%s:%d" % (mac or "", n))
	return {"id": sid, "fel": "stalker", "portal": portal, "mac": mac or "",
		"nume": numeCurat(nume) or (d[1] if d else portal)}


def sursaDemo():
	"""Demo list: no name written (the type name is shown, translated), a single id."""
	return {"id": idSursa("demo", "lista-demo"), "fel": "demo", "nume": ""}


# fields that can be shown; password and address with password do not leave here.
def publica(s):
	"""What can be shown about a source, on the TV and on the web page: no password and no address with password."""
	fel = s.get("fel")
	rez = {
		"id": s.get("id"), "fel": fel, "nume": s.get("nume") or "", "canale": int(s.get("canale") or 0),
		"grupe": len(s.get("grupe_lista") or ()), "ascunse": len(s.get("ascunse") or ()), "ora": int(s.get("ora") or 0), "eroare": s.get("eroare") or "",
		"taiate": int(s.get("taiate") or 0), "sarite": int(s.get("sarite") or 0), "fara_https": bool(s.get("fara_https")),
		"expira": int(s.get("expira") or 0),
		"player": playerSursa(s), "piconuri": s.get("piconuri") is True,
		"epg_stare": s.get("epg_stare") or "", "epg_evenimente": int(s.get("epg_evenimente") or 0),
		"epg_mesaj": s.get("epg_mesaj") or "",
	}
	rez.update({k: s.get(k) or "" for k in ("adresa", "server", "portal", "utilizator", "parola", "user_agent", "referer", "x_user_agent", "stb_type", "epg_personal")})
	if "neconectata" in s:
		rez["neconectata"] = bool(s["neconectata"])
	# 0.7.7 (BQT): how many TV channels and movies entered and how many movies were cut (HdsIptvClient.textTaiate); a source brought by
	# an old version doesn't have them, and the card text then remains the general one
	if "taiate_filme" in s:
		rez.update(vii=int(s.get("vii") or 0), filme=int(s.get("filme") or 0), taiate_filme=int(s.get("taiate_filme") or 0))
	if fel == "m3u":
		rez["gazda"] = gazdaAdresei(s.get("adresa"))
	elif fel == "xtream":
		rez["gazda"] = gazdaAdresei(s.get("baza") or s.get("server")) or (desparteServer(s.get("server")) or ("", ""))[1]
		rez["utilizator"] = s.get("utilizator") or ""
	elif fel == "stalker":
		rez["gazda"] = gazdaAdresei(s.get("baza") or s.get("portal")) or (desparteServer(s.get("portal")) or ("", ""))[1]
		rez["mac"] = s.get("mac") or ""
	return rez


def citesteSursePublic():
	return [publica(s) for s in citesteSurse()]


def acum():
	return int(time.time())


# ------------------------------------------------------------------ Yes/No functions (setup.xml hds_iptv_functii)

def optiune(nume, implicit=True):
	"""config.usage.hds_iptv_<name> (ghid_pornire, sign, timp_pornire, 4k). Without config (PC tests): default."""
	try:
		from Components.config import config
		return bool(getattr(config.usage, "hds_iptv_" + nume).value)
	except Exception:
		return implicit


# ------------------------------------------------------------------ channels that failed to start last time.
# A small file, separate from bouquets and the channel list: {"<source>/<key>": time} or, with reason, {"<source>/<key>": [time, reason]}
# (REASONS). The channel list reads it when changed (an os.stat). It is written only on a crash and at the first boot after one.

# reason in short, from what the relay and player know (Components/HdsIptvRedare._reason); the text is translated by the list upon display
MOTIVE = {
	"server": N_("serverul nu răspunde"),
	"adresa": N_("adresa canalului nu mai există"),
	"refuz": N_("serverul a refuzat canalul (contul sau țara)"),
	"conexiuni": N_("contul a atins limita de conexiuni"),
	"format": N_("receptorul nu poate reda formatul"),
	"drm": N_("protejat (DRM)"),
	"gol": N_("de la server nu vine nimic"),
	"retea": N_("fără internet"),
}

MAX_NEFUNCTIONALE = 5000
_nefunctionale = (None, {})
_nefunctionaleLa = None


def _caleNefunctionale():
	return _cale("nefunctionale.json")


def nefunctionale():
	"""{"<source>/<key>": time} of channels that did not start last time."""
	global _nefunctionale, _nefunctionaleLa
	acum = time.monotonic()
	if _nefunctionaleLa is not None and _nefunctionaleLa[0] is _nefunctionale and 0 <= acum - _nefunctionaleLa[1] < 1.0:
		return _nefunctionale[1]
	try:
		st = os.stat(_caleNefunctionale())
		semn = (st.st_mtime, st.st_size)
	except OSError:
		_nefunctionale = (None, {})
		_nefunctionaleLa = (_nefunctionale, acum)
		return {}
	if _nefunctionale[0] == semn:
		_nefunctionaleLa = (_nefunctionale, acum)
		return _nefunctionale[1]
	try:
		with open(_caleNefunctionale(), encoding="utf-8") as f:
			date = json.load(f)
		date = date if isinstance(date, dict) else {}
	except (IOError, OSError, ValueError):
		date = {}
	_nefunctionale = (semn, date)
	_nefunctionaleLa = (_nefunctionale, acum)
	return date


def eNefunctional(cale, semne=None):
	if semne is None:
		semne = nefunctionale()
	if not semne:
		return False
	sid, cheie = desparteCale(cale)
	return sid is not None and ("%s/%s" % (sid, cheie)) in semne


def numeDinBuchete(cale, director=None):
	"""The internet channel name from its groups (#DESCRIPTION), or "". For zaps that arrived without a name (/api/zap of
	applications, channel remembered): without it, the bar and /api/statusinfo showed an empty name."""
	import glob
	sid, cheie = desparteCale(cale)
	if sid is None:
		return ""
	semn = "%s/%s" % (sid, cheie)
	for f in glob.glob(os.path.join(director or DIRECTOR, PREFIX_GRUPA + "*.tv")):
		try:
			with open(f, encoding="utf-8", errors="replace") as fis:
				gasit = False
				for r in fis:
					if not r.strip():
						continue
					if gasit and r.startswith("#DESCRIPTION "):
						return r[13:].strip()
					gasit = r.startswith("#SERVICE ") and semn in r.replace("%3a", ":").replace("%3A", ":")
		except (IOError, OSError):
			continue
	return ""


def motivNefunctional(cale, semne=None):
	"""(code from REASONS or "", codec text or "") of the channel that did not start; ("", "") if it started or it is unknown."""
	sid, cheie = desparteCale(cale)
	if semne is None:
		semne = nefunctionale()
	v = semne.get("%s/%s" % (sid, cheie)) if sid is not None else None
	if isinstance(v, list) and len(v) > 1 and v[1] in MOTIVE:
		return v[1], (v[2] if len(v) > 2 and isinstance(v[2], str) else "")
	return "", ""


def _scrieNefunctionale(date):
	global _nefunctionale, _nefunctionaleLa
	with _LACAT:
		_asiguraDosar()
		_scrie(_caleNefunctionale(), json.dumps(date, separators=(",", ":")).encode("utf-8"), 0o600)
		_nefunctionale = (None, {})
		_nefunctionaleLa = None


def noteazaNefunctional(sid, cheie, motiv="", codec=""):
	if not optiune("semn"):
		return
	date = dict(nefunctionale())
	date["%s/%s" % (sid, cheie)] = [acum(), motiv, codec[:40]] if motiv in MOTIVE else acum()
	if len(date) > MAX_NEFUNCTIONALE:
		# values are time (old files) or [time, reason, codec]: in Python 3 int and list are not comparable.
		for k in sorted(date, key=lambda x: date[x][0] if isinstance(date[x], list) else date[x])[:len(date) - MAX_NEFUNCTIONALE]:
			del date[k]
	_scrieNefunctionale(date)


def stergeNefunctional(sid, cheie):
	date = nefunctionale()
	k = "%s/%s" % (sid, cheie)
	if k in date:
		date = dict(date)
		del date[k]
		_scrieNefunctionale(date)


# ------------------------------------------------------------------ startup time of working channels
# {"<source>/<key>": [tenths of a second, ...]} (last PORNIRI_TINUTE), kept in memory; written to disk (porniri.json) at most once
# every SCRIERE_PORNIRI_S and only if something changed, so not on every zap.

PORNIRI_TINUTE = 5
MAX_PORNIRI = 5000
SCRIERE_PORNIRI_S = 600
_porniri = None
_porniri_schimbate = False
_porniri_scrise = 0.0


def _caleaPorniri():
	return _cale("porniri.json")


def porniri():
	global _porniri
	if _porniri is None:
		try:
			with open(_caleaPorniri(), encoding="utf-8") as f:
				d = json.load(f)
			_porniri = dict((k, [int(x) for x in v][-PORNIRI_TINUTE:]) for k, v in d.items()
				if isinstance(k, str) and isinstance(v, list)) if isinstance(d, dict) else {}
		except (IOError, OSError, ValueError, TypeError):
			_porniri = {}
	return _porniri


def notaPornire(sid, cheie, secunde, ceas=time.monotonic):
	"""The channel started in `secunde`. In memory; rarely on disk (scriePorniri)."""
	global _porniri_schimbate
	if not optiune("timp_pornire") or secunde is None or not 0 <= secunde < 600:
		return
	d = porniri()
	k = "%s/%s" % (sid, cheie)
	lista = d.pop(k, [])[-(PORNIRI_TINUTE - 1):] + [int(round(secunde * 10))]
	d[k] = lista               # at the end: the newest; when full, the oldest are removed.
	while len(d) > MAX_PORNIRI:
		del d[next(iter(d))]
	_porniri_schimbate = True
	scriePorniri(ceas=ceas)


def scriePorniri(tot=False, ceas=time.monotonic):
	"""On disk if something changed and SCRIERE_PORNIRI_S has passed since the last write (all=True: now, at exit)."""
	global _porniri_schimbate, _porniri_scrise
	if not _porniri_schimbate or _porniri is None:
		return False
	acum_ = ceas()
	if not tot and _porniri_scrise and acum_ - _porniri_scrise < SCRIERE_PORNIRI_S:
		return False
	try:
		with _LACAT:
			_asiguraDosar()
			_scrie(_caleaPorniri(), json.dumps(_porniri, separators=(",", ":")).encode("utf-8"), 0o600)
	except (IOError, OSError) as e:
		print("[HdsIptvSurse] porniri: %s" % type(e).__name__)
		return False
	_porniri_schimbate = False
	_porniri_scrise = acum_
	return True


def timpPornire(cale, timpi=None):
	"""Average of the last starts, in seconds (one decimal), or None."""
	if not optiune("timp_pornire"):
		return None
	sid, cheie = desparteCale(cale)
	if timpi is None:
		timpi = porniri()
	v = timpi.get("%s/%s" % (sid, cheie)) if sid is not None else None
	return round(sum(v) / 10.0 / len(v), 1) if v else None


# ------------------------------------------------------------------ old settings

def scoateSetarileVechi(config=None):
	"""Until 0.7.0, access data was stored in config.hds_iptv.* (in settings, which is not 0600). Once: an Xtream account or a
	portal found there moves to sources, and the lines disappear from settings. Old list hds_iptv_surse.conf the same."""
	mutate = False
	vechi = os.path.join(DIRECTOR, "hds_iptv_surse.conf")
	try:
		with open(vechi, encoding="utf-8") as f:
			for rand in f:
				parti = rand.rstrip("\r\n").split("|", 2)
				if len(parti) == 3 and parti[0] == "m3u":
					adresa = adresaListaBuna(parti[2])
					if adresa:
						adaugaSursa(sursaNouaM3U(adresa, parti[1]))
						mutate = True
		os.unlink(vechi)
	except (IOError, OSError):
		pass
	try:
		with open(os.path.join(DIRECTOR, "settings"), encoding="utf-8", errors="replace") as f:
			if "config.hds_iptv." not in f.read():
				return mutate
	except (IOError, OSError):
		return mutate
	try:
		if config is None:
			from Components.config import config
		from Components.config import ConfigSubsection, ConfigText
	except ImportError:
		return mutate
	if "hds_iptv" in config.content.items:
		return mutate
	config.hds_iptv = ConfigSubsection()
	cheile = ("tip_sursa", "m3u_cale", "stalker_portal", "stalker_mac", "xtream_server", "xtream_port", "xtream_user", "xtream_parola")
	valori = {}
	for k in cheile:
		setattr(config.hds_iptv, k, ConfigText(default="", fixed_size=False))
		valori[k] = getattr(config.hds_iptv, k).value
	server, port = valori["xtream_server"], valori["xtream_port"]
	if server and valori["xtream_user"] and valori["xtream_parola"]:
		adresa = server if not port or desparteServer(server) is None or desparteServer(server)[2] else "%s:%s" % (server, port)
		if desparteServer(adresa):
			adaugaSursa(sursaNouaXtream(adresa, valori["xtream_user"], valori["xtream_parola"]))
			mutate = True
	if valori["stalker_portal"] and macBun(valori["stalker_mac"]) and desparteServer(valori["stalker_portal"]):
		adaugaSursa(sursaNouaStalker(valori["stalker_portal"], valori["stalker_mac"]))
		mutate = True
	if valori["m3u_cale"] and adresaListaBuna(valori["m3u_cale"]):
		adaugaSursa(sursaNouaM3U(adresaListaBuna(valori["m3u_cale"])))
		mutate = True
	schimbat = False
	for k in cheile:
		el = getattr(config.hds_iptv, k)
		if el.value:
			schimbat = True
		el.value = ""
		el.save()
	if schimbat:
		try:
			from Components.config import configfile
			configfile.save()
		except ImportError:
			pass
	return mutate


# ------------------------------------------------------------------ live internet stream (0.7.5, IPV).
# Left/right when viewing with "volume" setting (Screens/InfoBarGenerics._hdsVolumPrivit): on a seekable internet stream (IPTV
# 4097/5001/5002 from lists or user bouquets) keys remain mapped to volume while the stream is live. Movies, series,
# archive shows, and files remain mapped to seeking (Ozgur, Vu+ Solo SE, e-mail 6318).

REF_DVB = 1
EXTENSII_FILM = (".mp4", ".mkv", ".avi", ".mov", ".m4v", ".wmv", ".flv", ".mpg", ".mpeg", ".webm", ".divx", ".vob", ".3gp")
SEMNE_NE_DIRECT = ("/movie/", "/series/", "/timeshift/", "/vod/", "catchup", "utc=", "lutc=", "archive=", "timeshift=")


_PREFIXE_FLUX = tuple(s + "://" for s in SCHEME_FLUX)


def _schemaFlux(cale):
	c = (cale or "").lower()
	return c.startswith(_PREFIXE_FLUX)


def fluxInDirect(tip_ref, cale):
	"""-> True when the reference (type and decoded path) is a live internet stream: not DVB, stream address, without signs of a movie,
	a series, or a show from the archive (the v/e/a keys of our relay, /movie/, /series/, /timeshift/, catchup, movie extensions).
	The stream length is checked by the caller (a movie has length, a live stream does not)."""
	c = (cale or "").replace("%3a", ":").replace("%3A", ":")
	if tip_ref == REF_DVB or not _schemaFlux(c):
		return False
	sid, cheie = desparteCale(c)
	if cheie:
		if cheie[0] in ("v", "e") and "." in cheie:
			return False
		try:
			from Components.HdsIptvClient import eArhiva
			if eArhiva(cheie):
				return False
		except Exception:
			if re.match(r"^a\d{1,12}-\d{12}-\d{1,4}$", cheie):
				return False
		return True
	jos = c.lower()
	if any(s in jos for s in SEMNE_NE_DIRECT):
		return False
	drum = jos.split("?", 1)[0].split("#", 1)[0]
	return not drum.endswith(EXTENSII_FILM)


# ------------------------------------------------------------------ user IP bouquets under "IPTV" (0.7.5, IPV). The
# "IPTV" entry in the Satellites tab also shows user-created bouquets (PC editors, Bouquet Maker) that contain only internet channels
# (4097/5001/5002 and other players, http/https/rtsp addresses...), as groups named after the bouquet (Gpiupiu, forum 801 #2537). No duplicates:
# our bouquets (root, groups) and those containing only channels from these sources are excluded; a bouquet listed twice in the index
# appears once. A mixed bouquet (including satellite channels) remains only in Bouquets: the core cannot show only a part of a bouquet.
# Nothing is written: the rows are the user's bouquet files, already loaded via bouquets.tv.

_MEMORIE_OM = {}       # file -> (file sign, reading result)
_MEMORII_OM = {}       # directory -> view prepared only on the work thread
_LACAT_MEMORII_OM = threading.Lock()
_GAZDE_LOCALE = ("127.0.0.1", "localhost", "[::1]")


def _semnFisierOm(cale, erori=False):
	try:
		st = os.stat(cale)
		return st.st_mtime_ns, st.st_ctime_ns, st.st_size, st.st_ino
	except (FileNotFoundError, NotADirectoryError):
		return None
	except OSError:
		if erori:
			raise
		return None


class _MemorieBucheteOm:
	"""A complete view, published in one piece; readers do not wait for the thread."""
	def __init__(self, director, interval):
		self.director = director
		self.interval = interval
		self.vedere = ((), (), {})
		self.semn = None
		self.index_semn = None
		self.fisiere = []
		self.stop = threading.Event()
		self.fir = threading.Thread(target=self._bucla, name="HdsBucheteOm", daemon=True)

	def opreste(self):
		self.stop.set()
		self.fir.join(10)

	def _bucla(self):
		while not self.stop.is_set():
			try:
				self._citeste()
			except Exception as e:
				# Neither the file name nor the content enters the log.
				print("[HdsIptvSurse] memoria buchetelor: %s" % type(e).__name__)
			self.stop.wait(self.interval)

	def _citeste(self):
		index = os.path.join(self.director, "bouquets.tv")
		index_semn = _semnFisierOm(index, erori=True)
		if self.semn is None or index_semn != self.index_semn:
			fisiere = [f for f in _fisiereIndex(self.director, erori=True) if _buchetOmEligibil(f)] if index_semn is not None else []
			if index_semn != _semnFisierOm(index, erori=True):
				return
			self.fisiere, self.index_semn = fisiere, index_semn
		semne = tuple((f, _semnFisierOm(os.path.join(self.director, f), erori=True)) for f in self.fisiere)
		semn = (index_semn, semne)
		if self.semn == semn:
			return
		randuri, harta = [], {}
		for fisier, asteptat in semne:
			if self.stop.is_set():
				return
			citit_semn, citit = _citireOm(self.director, fisier, erori=True)
			if citit_semn != asteptat:
				return
			if citit is None:
				continue
			nume, cai, amestecat = citit
			if amestecat or not cai:
				continue
			nume = nume or fisier
			randuri.append((fisier, nume, len(cai)))
			for c in cai:
				harta.setdefault(c, (fisier, nume))
		# An import can replace the index or a bouquet during reading.
		if index_semn != _semnFisierOm(index, erori=True) or any(
			s != _semnFisierOm(os.path.join(self.director, f), erori=True) for f, s in semne):
			return
		self.vedere = (tuple(randuri), semn, harta)
		self.semn = semn
		pastrate = {os.path.join(self.director, f) for f in self.fisiere}
		for cale in list(_MEMORIE_OM):
			if os.path.dirname(cale) == self.director and cale not in pastrate:
				_MEMORIE_OM.pop(cale, None)


def pornesteMemoriaOm(director=None, interval=2.0):
	"""At startup, including without sources: analysis and tracking of bouquets in the background."""
	director = os.path.abspath(director or DIRECTOR)
	with _LACAT_MEMORII_OM:
		memorie = _MEMORII_OM.get(director)
		if memorie is None:
			memorie = _MemorieBucheteOm(director, interval)
			_MEMORII_OM[director] = memorie
			try:
				memorie.fir.start()
			except Exception:
				_MEMORII_OM.pop(director, None)
				raise
		return memorie


def _vedereOm(director):
	memorie = _MEMORII_OM.get(os.path.abspath(director or DIRECTOR))
	if memorie is None and director is None:
		memorie = pornesteMemoriaOm()
	return memorie.vedere if memorie is not None else None


def _buchetOmEligibil(fisier):
	return fisier != BUCHET_RADACINA and not fisier.startswith(PREFIX_GRUPA) and fisier.endswith(".tv")


def _fisiereIndex(director=None, erori=False):
	"""Bouquets from bouquets.tv, in order, without repetitions: [file name]."""
	cale = os.path.join(director or DIRECTOR, "bouquets.tv")
	try:
		with open(cale, encoding="utf-8", errors="replace") as f:
			text = f.read()
	except (IOError, OSError):
		if erori:
			raise
		return []
	rez = []
	for rand in text.splitlines():
		if rand.startswith("#SERVICE") and 'FROM BOUQUET "' in rand:
			nume = rand.split('FROM BOUQUET "', 1)[1].split('"', 1)[0]
			if nume and "/" not in nume and "\\" not in nume and nume not in rez:
				rez.append(nume)
	return rez


def _caleDinRand(rest):
	"""(type, flags, decoded path) from the text after "#SERVICE ", or None."""
	parti = rest.strip().split(":", 10)
	if len(parti) < 10:
		return None
	try:
		tip = int(parti[0])
		steaguri = int(parti[1])
	except ValueError:
		return None
	cale = parti[10].split(":", 1)[0] if len(parti) > 10 else ""
	if "%" in cale:
		# The usual case has only the schema separator encoded.
		decodata = cale.replace("%3a", ":").replace("%3A", ":")
		try:
			cale = unquote(cale) if "%" in decodata else decodata
		except Exception:
			pass
	return tip, steaguri, cale


def _gazdaLocala(cale):
	try:
		gazda = (urlsplit(cale).netloc or "").rsplit("@", 1)[-1].lower()
	except Exception:
		return False
	gazda = gazda.rsplit(":", 1)[0] if not gazda.startswith("[") else gazda.split("]", 1)[0] + "]"
	return gazda in _GAZDE_LOCALE or gazda.startswith("127.")


def citesteBuchetOm(cale, erori=False):
	"""-> (bouquet name, [external internet channel paths], mixed) from a user bouquet. mixed: also has other services (satellite,
	cable, terrestrial, files, local relays, folders); channels from the sources here (relay 8897) are not counted, but they do not
	make the bouquet mixed."""
	nume = ""
	cai = []
	amestecat = False
	fundal = threading.current_thread() is not threading.main_thread()
	try:
		with open(cale, encoding="utf-8", errors="replace") as f:
			for nr, rand in enumerate(f):
				if fundal and nr and not nr % 256:
					time.sleep(.001)     # leaves room for keys even on small processors
				if rand.startswith("#NAME"):
					nume = rand[5:].strip()
					continue
				if not rand.startswith("#SERVICE"):
					continue
				d = _caleDinRand(rand[8:])
				if d is None:
					continue
				tip, steaguri, c = d
				if steaguri & 64:      # marcaj
					continue
				if steaguri & 1 or tip == REF_DVB or not _schemaFlux(c) or _gazdaLocala(c):
					if not e_cale_iptv(c):
						amestecat = True
					continue
				cai.append(c)
	except (IOError, OSError):
		if erori:
			raise
		return nume, [], True
	return nume, cai, amestecat


def _citireOm(director, fisier, erori=False):
	cale = os.path.join(director, fisier)
	semn = _semnFisierOm(cale, erori=erori)
	if semn is None:
		_MEMORIE_OM.pop(cale, None)
		return None, None
	vechi = _MEMORIE_OM.get(cale)
	if vechi is not None and vechi[0] == semn:
		return semn, vechi[1]
	rez = citesteBuchetOm(cale, erori=True) if erori else citesteBuchetOm(cale)
	if semn != _semnFisierOm(cale, erori=erori):
		return None, None
	_MEMORIE_OM[cale] = (semn, rez)
	return semn, rez


def bucheteOm(director=None):
	"""User bouquets under IPTV; after startup, only the view prepared in the background."""
	vedere = _vedereOm(director)
	if vedere is not None:
		return list(vedere[0])
	director = director or DIRECTOR
	rez = []
	for fisier in _fisiereIndex(director):
		if not _buchetOmEligibil(fisier):
			continue
		semn, citit = _citireOm(director, fisier)
		if citit is None:
			continue
		nume, cai, amestecat = citit
		if amestecat or not cai:
			continue
		rez.append((fisier, nume or fisier, len(cai)))
	return rez


def refBuchetOm(fisier):
	return _refGrupa(fisier)


def numarCanaleOm(director=None):
	return sum(n for _f, _nume, n in bucheteOm(director))


def semnaturaOm(director=None):
	"""Changes when bouquets.tv or a bouquet shown under "IPTV" changes: the satellite list is rebuilt then."""
	vedere = _vedereOm(director)
	if vedere is not None:
		return vedere[1]
	director = director or DIRECTOR
	semne = []
	for fisier in ["bouquets.tv"] + [b[0] for b in bucheteOm(director)]:
		try:
			st = os.stat(os.path.join(director, fisier))
			semne.append((fisier, st.st_mtime, st.st_size))
		except OSError:
			semne.append((fisier, None, None))
	return tuple(semne)


def harteOm(director=None):
	"""{decoded channel path: (file, bouquet name)} for channels from user bouquets shown under "IPTV"; a channel in multiple bouquets
	remains at the first one (no duplicates). For the web page of the list (groups by bouquet); called once per list."""
	vedere = _vedereOm(director)
	if vedere is not None:
		return vedere[2]
	director = director or DIRECTOR
	rez = {}
	for fisier, nume, _n in bucheteOm(director):
		citit = _MEMORIE_OM.get(os.path.join(director, fisier))
		if citit is None:
			continue
		for c in citit[1][1]:
			rez.setdefault(c, (fisier, nume))
	return rez
