# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# filme_web.py: "Current movie" in the web interface (HdsWebControl), the pair for the movie player and the movie list
# on the TV.
#
# On TV: movie list (Screens/MovieSelection.py: movies and recordings in a folder, resume point), movie player
# (MoviePlayer, Screens/InfoBar.py) with InfoBarSeek (pause, digit jumps, seeking with >> and <<), resume prompt
# (InfoBarCueSheetSupport), and message for an unplayable movie (InfoBarFilmRefuz, texts in Components/HdsFilmRedare.py);
# "On movie start / stop / end" settings (config.usage.on_movie_start, on_movie_stop,
# on_movie_eof, in setup.xml under Personalization). Here: which movie is playing (a
# file; a stream only when started by the movie player, not an internet channel from the main bar), position and
# duration, status (playing, paused, seeking, stopped after refusal), resume point in <movie>.cuts,
# refusal message, buttons (pause and play, jumps, seeking, "Jump to"), the three settings, and the list of
# movies from the TV folder, with the resume point and movie start ("Resume" or "From beginning", without
# a prompt on the TV). Commands pass
# through the TV movie bar (InfoBarSeek) so the TV shows the same status (">> 8x", pause); without it (a
# movie started without the player), directly through the service.
#
# Routes (common gate HdsJsonResource: local network, then ?token= or the associated browser
# cookie; anything that changes something requires, with cookie,
#   POST, same origin and the panel's CSRF header): GET /api/movies current
#   movie and settings POST /api/movies-command?fa=pause|play|forward|backward pause, play, seek
#   (like >> and << on the remote; on a movie from the network they open the winding on the bar, Components/HdsDerulare.py:
#   fa=go jumps to the place it reached, fa=stay goes on from where the movie was) POST /api/movies-command?fa=jump&seconds=-60..
#   jump forward or backward POST /api/movies-command?fa=to&seconds=N
#   jump to a position POST /api/movies-set?start=ask&stop=..&end=..
#   settings (any of them) GET /api/movies-list movies from the movie list
#   folder POST /api/movies-start?path=..&de_la=resume|start starts a movie on the TV from
#                                                              under the movie locations
#   (and subfolders: STARTING, below) GET /movies page
#
# DECODING: a "Decode later" recording not yet decoded (Components/HdsDecodare.py, only with the decoder program on
# the receiver) has "semn_decodare" in the list (the same sign as the TV list), and starting it responds with the message
# from the TV instead of showing a black screen.
#
# THREAD: render_GET / render_POST runs on the enigma2 thread; commands are short (servicemp3 performs jumps, pause,
# and play on the movie thread, lib/service/servicemp3.cpp). The movie list reads the disk (folder, sizes, .cuts and
# .meta files) on a separate thread; the result is passed to the enigma2 thread via a eTimer, and the response
# is sent at the end (NOT_DONE_YET). The file imports nothing from enigma2 on load: PC tests provide their session,
# bar, settings, and text module.

import os

TIP_FILM = 4097
# A recording (.ts) runs as a DVB service with path (1:0:0:0:0:0:0:0:0:0:<path>, _reference); a live channel also has type
# 1, but without path.
TIP_DVB = 1
SALT_MAX_S = 6 * 3600
MAX_TEXT = 40
MAX_CALE = 1024
MAX_FILME = 500
# files counted in a folder (only date and size) before choosing the newest MAX_FILME: a huge folder does not hold
# the list thread indefinitely
MAX_CANDIDATI = 10000
TERMEN_LISTA_S = 20
# movie list files on the TV that have an image: servicemp3 movies (felurileFilmelor from servicemp3.cpp) and
# recordings (.ts); music from the same folder is not here
EXTENSII_FILME = ("mkv", "webm", "mp4", "m4v", "mov", "3gp", "avi", "divx", "mpg", "mpeg", "vob", "dat", "flv", "ogv")
EXTENSIE_INREGISTRARE = "ts"


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: table texts are translated upon use."""
	return text


def _t(text):
	"""Translation of enigma2 (_ function from builtins), or the text itself if it does not exist (on PC)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


# (name in request, setting from config.usage, label: same as on the TV, in setup.xml).
SETARI = (
	("pornire", "on_movie_start", N_("La pornirea unui film")),
	("oprire", "on_movie_stop", N_("La oprirea unui film")),
	("sfarsit", "on_movie_eof", N_("La sfârșitul unui film")),
	("iesire", "hds_exit_film", N_("EXIT în timpul filmului")),
	("bara_salt", "show_infobar_on_skip", N_("Arată bara la salturi și derulare")),
)
# What response to the resume prompt brings the start from the page (InfoBarCueSheetSupport.hdsPornireFilm).
PORNIRI = {"loc": "resume", "inceput": "beginning"}

TXT_FARA_FILM = N_("Niciun film nu merge acum.")
TXT_FARA_DERULARE = N_("Derularea nu merge acum. Încearcă din nou după ce pornește filmul.")
TXT_COMANDA = N_("Comanda nu există.")
TXT_SECUNDE = N_("Numărul de secunde nu este bun.")
TXT_FACUT = N_("Gata.")
TXT_NU_MERGE = N_("Receptorul nu a putut face asta acum.")
TXT_ALEGERE = N_("Alegerea „%s” nu există pentru „%s”.")
TXT_NIMIC = N_("Nu s-a trimis nicio setare.")
TXT_SALVAT = N_("Salvat.")
TXT_REDARE = N_("Redare")
TXT_PAUZA = N_("Pauză")
TXT_SFARSIT = N_("Sfârșit")
TXT_INAINTE = N_("Derulare înainte %s")
TXT_INAPOI = N_("Derulare înapoi %s")
TXT_OPRIT = N_("Oprit: filmul nu se poate reda.")
TXT_DOSAR = N_("Dosarul filmelor nu se poate citi.")
TXT_LISTA_INCETA = N_("Discul nu a răspuns la timp. Încearcă încă o dată.")
TXT_FILM_LIPSA = N_("Filmul nu este într-un dosar al filmelor de pe receptor.")
TXT_ALT_ECRAN = N_("Pe televizor este deschis alt ecran. Închide-l și încearcă încă o dată.")
TXT_PORNESTE = N_("Filmul pornește pe televizor.")
TXT_CONFIRM_STERGE = N_("Ștergi filmul și fișierele asociate?")
TXT_FILM_ACTIV = N_("Filmul este în redare sau se înregistrează acum.")
TXT_STERGE_ESUAT = N_("Filmul nu s-a putut șterge.")


def _config(cfg=None):
	if cfg is not None:
		return cfg
	from Components.config import config
	return config


def _f(F=None):
	if F is not None:
		return F
	from Components import HdsFilmRedare
	return HdsFilmRedare


def baraFilmului():
	"""Bar on the TV that has the service (top of ServiceEventTracker stack), if it knows seeking (InfoBarSeek)."""
	try:
		from Components.ServiceEventTracker import ServiceEventTracker
		stiva = ServiceEventTracker.InfoBarStack
		if stiva:
			bara = stiva[-1]
			if hasattr(bara, "setSeekState") and hasattr(bara, "doSeekRelative") and hasattr(bara, "seekstate"):
				return bara
	except Exception as e:
		print("[HdsWebControl] filme: bara filmului: %s" % e)
	return None


def _derularea(bara):
	"""The winding on the bar open on the TV for a movie from the network (Components/HdsDerulare.py), or None."""
	return getattr(bara, "hdsDerulare", None) if bara is not None else None


def _sePoateDerula(sesiune, bara, seek):
	"""True when >> and << do something: winding with pictures (a file) or on the bar (a movie from the network)."""
	try:
		if seek.isCurrentlySeekable() & 2:
			return True
		if not hasattr(bara, "hdsDeruleaza"):
			return False
		from Components import HdsDerulare
		return HdsDerulare.locul(sesiune) is not None
	except Exception:
		return False


def _pts(rezultat):
	"""(error, pts) from getPlayPosition / getLength -> pts or None."""
	try:
		if rezultat and not rezultat[0] and rezultat[1] >= 0:
			return int(rezultat[1])
	except (TypeError, IndexError):
		pass
	return None


def textStare(semn):
	"""Bar sign (">", "||", "END", ">> 8x", "<< 4x") for everyone to understand."""
	semn = (semn or "").strip()
	if semn in ("", ">"):
		return _t(TXT_REDARE)
	if semn == "||":
		return _t(TXT_PAUZA)
	if semn == "END":
		return _t(TXT_SFARSIT)
	if semn.startswith(">>"):
		return _t(TXT_INAINTE) % semn[2:].strip()
	if semn.startswith("<<"):
		return _t(TXT_INAPOI) % semn[2:].strip()
	return semn


def adresaFaraAcces(cale):
	"""Address of a stream without user, password and parameters ("http://u:p@host:8080/f.mkv?t=1"
	-> "http://host:8080/f.mkv"): subscription URLs often contain credentials."""
	schema, sep, rest = (cale or "").partition("://")
	if not sep:
		return cale or ""
	rest = rest.split("?", 1)[0].split("#", 1)[0]
	gazda, bara, drum = rest.partition("/")
	gazda = gazda.rsplit("@", 1)[-1]
	return schema + "://" + gazda + bara + drum


def _filmul(sesiune, bara=None, F=None):
	"""(reference, service) of the movie that is running, or (None, None). An internet stream counts only when
	the movie player started it (bar has leavePlayer): an internet channel from the main bar is not a movie."""
	if sesiune is None:
		return None, None
	try:
		ref = sesiune.nav.getCurrentlyPlayingServiceReference()
		serviciu = sesiune.nav.getCurrentService()
	except Exception:
		return None, None
	if ref is None or serviciu is None:
		return None, None
	tip = getattr(ref, "type", None)
	if tip != TIP_FILM and not (tip == TIP_DVB and (ref.getPath() or "")):
		return None, None
	if F is not None and F.esteFlux(ref.getPath() or "") and not hasattr(bara, "leavePlayer"):
		return None, None
	return ref, serviciu


def _locTinutMinte(serviciu):
	try:
		cue = serviciu.cueSheet()
		lista = cue.getCutList() if cue is not None else []
	except Exception:
		return None
	ultima = None
	for pts, fel in lista or []:
		if fel == 3:
			ultima = int(pts)
	return ultima


def _descriereFilm(sesiune, bara, F):
	ref, serviciu = _filmul(sesiune, bara, F)
	if ref is None:
		return None
	cale = ref.getPath() or ""
	flux = F.esteFlux(cale)
	info = serviciu.info()
	seek = serviciu.seek()
	nume = ""
	try:
		nume = info.getName() if info is not None else ""
	except Exception:
		nume = ""
	if not nume:
		nume = cale.rsplit("/", 1)[-1]
	if flux:
		# Name of a stream without access data and without address parameters (often a subscription key).
		nume = adresaFaraAcces(nume) if "://" in nume else nume.split("?", 1)[0].split("#", 1)[0].rsplit("@", 1)[-1]
	pozitie = lungime = None
	derulare = False
	if seek is not None:
		pozitie = _pts(seek.getPlayPosition())
		lungime = _pts(seek.getLength())
		if pozitie is not None:
			from Components import HdsTimpFilm
			pozitie = HdsTimpFilm.pozitie(pozitie, cale)
		derulare = _sePoateDerula(sesiune, bara, seek)
	video = sunet = ""
	verdict = None
	if info is not None:
		try:
			from enigma import iServiceInformation
			video = info.getInfoString(iServiceInformation.sTagVideoCodec) or ""
			sunet = info.getInfoString(iServiceInformation.sTagAudioCodec) or ""
		except Exception:
			pass
		v = F.verdictDinInfo(info, cale)
		verdict = v.dict() if v is not None else None
	oprit = bool(verdict and verdict.get("refuza"))
	ultima = _locTinutMinte(serviciu)
	semn = bara.seekstate[3] if bara is not None and getattr(bara, "seekstate", None) else ">"
	d = _derularea(bara)
	return {
		"tinta": None if d is None else {"loc": int(d.t.tinta), "text": d.t.text(), "viteza": d.t.semn(),
			"mergi": _t(N_("Continuă de la %s")) % d.t.text(), "ramai": _t(N_("Rămâi la %s")) % d.t.text(d.t.inceput)},
		"nume": nume,
		"cale": adresaFaraAcces(cale) if flux else cale,
		"flux": flux,
		"pozitie": pozitie // 90000 if pozitie is not None else None,
		"lungime": lungime // 90000 if lungime is not None else None,
		"text_pozitie": F.textTimp(pozitie, lungime),
		"text_lungime": F.textTimp(lungime),
		"stare": _t(TXT_OPRIT) if oprit else textStare(semn),
		"pauza": semn in ("||", "END"),
		"oprit": oprit,
		"derulare": derulare and not oprit,
		"imagine": video,
		"sunet": sunet,
		"loc": ultima // 90000 if ultima is not None else None,
		"text_loc": F.textTimp(ultima, lungime) if ultima is not None else "",
		"refuz": verdict,
		"ajutor_formate": F.ajutorFormate() if hasattr(F, "ajutorFormate") else "",
	}


def _optiuniSetare(element):
	# ConfigYesNo has no choices; keep boolean values when saving.
	if isinstance(element.value, bool):
		return [(True, N_("Da")), (False, N_("Nu"))]
	return [(x[0], x[1]) if isinstance(x, tuple) else (x, None) for x in element.choices.choices]


def _alegeri(element):
	rez = []
	for valoare, text in _optiuniSetare(element):
		rez.append([str(valoare), _t(text) if text else str(valoare)])
	return rez


def stare(sesiune=None, bara=None, cfg=None, F=None):
	"""For GET /api/movies."""
	F = _f(F)
	c = _config(cfg)
	if bara is None:
		bara = baraFilmului()
	setari = {}
	for nume, cheie, eticheta in SETARI:
		element = getattr(c.usage, cheie)
		setari[nume] = {"eticheta": _t(eticheta), "valoare": str(element.value), "alegeri": _alegeri(element)}
	return {
		"result": True,
		"film": _descriereFilm(sesiune, bara, F),
		"ordine": [x[0] for x in SETARI],
		"setari": setari,
	}


def _secunde(text, minim, maxim):
	try:
		n = int(str(text).strip())
	except (TypeError, ValueError):
		return None
	if n < minim or n > maxim:
		return None
	return n


def comanda(argumente, sesiune=None, bara=None, cfg=None, F=None):
	"""POST /api/movies-command: like the player keys on the TV."""
	F = _f(F)
	if bara is None:
		bara = baraFilmului()

	def _raspuns(bun, text):
		rez = stare(sesiune, bara, cfg, F)
		rez.update({"result": bun, "message": _t(text)})
		return rez

	ref, serviciu = _filmul(sesiune, bara, F)
	if ref is None:
		return _raspuns(False, TXT_FARA_FILM)
	fa = argumente.get("fa", "")
	seek = serviciu.seek()
	pauza = serviciu.pause()
	try:
		d = _derularea(bara)
		if d is not None and fa in ("mergi", "ramai", "redare", "pauza", "salt", "la", "stop"):
			# the winding on the bar is open on the TV: the same bar is moved from here
			if fa in ("mergi", "redare"):
				d.mergi()
			elif fa == "ramai":
				d.renunta()
			elif fa == "pauza":
				d.opreste()
			elif fa == "stop":
				d.opresteFilmul()
			else:
				s = _secunde(argumente.get("secunde"), -SALT_MAX_S if fa == "salt" else 0, SALT_MAX_S)
				if s is None:
					return _raspuns(False, TXT_SECUNDE)
				if fa == "salt":
					d.muta(s)
				else:
					d.pune(s)
					d.mergi()
		elif fa in ("mergi", "ramai"):
			pass           # closed meanwhile from the remote
		elif fa in ("subtitrari", "subtitrari-lista"):
			if bara is None or getattr(sesiune, "current_dialog", None) is not bara or not getattr(bara, "execing", False):
				return _raspuns(False, TXT_ALT_ECRAN)
			bara.hdsSubtitleActiune(fa == "subtitrari-lista")
		elif fa == "stop":
			if bara is None:
				return _raspuns(False, TXT_NU_MERGE)
			bara.leavePlayer()
		elif fa == "pauza":
			if bara is not None:
				if bara.seekstate != bara.SEEK_STATE_PAUSE:
					bara.pauseService()
			elif pauza is not None:
				pauza.pause()
		elif fa == "redare":
			if bara is not None:
				bara.unPauseService()
			elif pauza is not None:
				pauza.unpause()
		elif fa in ("salt", "la"):
			if seek is None:
				return _raspuns(False, TXT_NU_MERGE)
			if fa == "salt":
				s = _secunde(argumente.get("secunde"), -SALT_MAX_S, SALT_MAX_S)
				if not s:
					return _raspuns(False, TXT_SECUNDE)
				if bara is not None:
					bara.doSeekRelative(s * 90000)
				else:
					seek.seekRelative(1 if s > 0 else -1, abs(s) * 90000)
			else:
				lungime = _pts(seek.getLength())
				maxim = lungime // 90000 if lungime else SALT_MAX_S
				s = _secunde(argumente.get("secunde"), 0, maxim)
				if s is None:
					return _raspuns(False, TXT_SECUNDE)
				if bara is not None:
					bara.doSeek(s * 90000)
				else:
					seek.seekTo(s * 90000)
		elif fa in ("inainte", "inapoi"):
			if seek is None or not _sePoateDerula(sesiune, bara, seek):
				return _raspuns(False, TXT_FARA_DERULARE)
			if bara is not None and _derularea(bara) is None and not (seek.isCurrentlySeekable() & 2) and not getattr(bara, "execing", True):
				return _raspuns(False, TXT_ALT_ECRAN)
			if bara is not None:
				if fa == "inainte":
					bara.seekFwd()
				else:
					bara.seekBack()
			elif pauza is not None:
				viteza = _config(cfg).seek.enter_forward.value if fa == "inainte" else _config(cfg).seek.enter_backward.value
				pauza.setFastForward(int(viteza) if fa == "inainte" else -int(viteza))
		else:
			return _raspuns(False, TXT_COMANDA)
	except Exception as e:
		print("[HdsWebControl] filme: comanda %s: %s" % (fa, e))
		return _raspuns(False, TXT_NU_MERGE)
	return _raspuns(True, TXT_FACUT)


def seteaza(argumente, sesiune=None, bara=None, cfg=None, F=None, configfile=None):
	"""POST /api/movies-set: each sent value must be among the choices, otherwise nothing changes."""
	c = _config(cfg)
	noi = {}
	for nume, cheie, eticheta in SETARI:
		if nume not in argumente:
			continue
		element = getattr(c.usage, cheie)
		valoare = None
		for v, _text in _optiuniSetare(element):
			if str(v) == argumente[nume]:
				valoare = v
		if valoare is None:
			rez = stare(sesiune, bara, cfg, F)
			rez.update({"result": False, "message": _t(TXT_ALEGERE) % (argumente[nume][:MAX_TEXT], _t(eticheta))})
			return rez
		noi[cheie] = valoare
	if not noi:
		rez = stare(sesiune, bara, cfg, F)
		rez.update({"result": False, "message": _t(TXT_NIMIC)})
		return rez
	for cheie, valoare in noi.items():
		element = getattr(c.usage, cheie)
		element.value = valoare
		element.save()
	if configfile is None:
		from Components.config import configfile
	configfile.save()
	rez = stare(sesiune, bara, cfg, F)
	rez.update({"result": True, "message": _t(TXT_SALVAT)})
	return rez


# ------------------------------------------------------------------------------------------------ movie list

def dosarFilme(cfg=None):
	"""Movie list folder on the TV, without loading its screen."""
	c = _config(cfg)
	if cfg is None:
		try:
			from Components.UsageConfig import InitMovieListConfig
			InitMovieListConfig()
		except Exception as e:
			print("[HdsWebControl] filme: lista de filme: %s" % e)
	try:
		dosar = c.movielist.last_videodir.value
	except (AttributeError, KeyError):
		dosar = ""
	if not dosar:
		try:
			dosar = c.usage.default_path.value
		except (AttributeError, KeyError):
			dosar = "/media/hdd/movie/"
	return dosar


def _extensie(nume):
	return nume.rsplit(".", 1)[-1].lower() if "." in nume else ""


def _afisat(text):
	"""A name from disk for the page: enigma2 runs with C locale, so os.listdir gives diacritics as escaped
	bytes (surrogateescape); bytes are read as UTF-8."""
	try:
		return os.fsencode(text).decode("utf-8", "replace")
	except (UnicodeError, TypeError):
		return text


def _caleDisc(cale):
	"""Path coming from the page (UTF-8 text) as filename for Python (inverse of _displayed)."""
	try:
		return os.fsdecode(cale.encode("utf-8", "surrogateescape"))
	except (UnicodeError, AttributeError):
		return cale


def _deschideObisnuit(cale):
	"""File next to the movie (.cuts, .meta) opened for reading only if it is a regular file; None
	for a link (could point outside the place, e.g., to a password file), a pipe, or a device (reading
	could block and hold the list thread) and for any error."""
	import stat
	try:
		if os.path.islink(cale):
			return None
		fd = os.open(cale, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
			| getattr(os, "O_BINARY", 0))
	except (OSError, ValueError):
		return None
	try:
		if stat.S_ISREG(os.fstat(fd).st_mode):
			return os.fdopen(fd, "rb")
	except OSError:
		pass
	os.close(fd)
	return None


def _locDinCuts(cale):
	"""Last position (type 3) from <film>.cuts: pairs of 8 + 4 big-endian bytes, like for recordings."""
	f = _deschideObisnuit(cale + ".cuts")
	if f is None:
		return None
	try:
		with f:
			date = f.read(12 * 1000)
	except OSError:
		return None
	loc = None
	for i in range(0, len(date) - 11, 12):
		if int.from_bytes(date[i + 8:i + 12], "big") == 3:
			loc = int.from_bytes(date[i:i + 8], "big")
	return loc


def _titluInregistrare(cale):
	"""Title of a recording from <recording>.meta (second row), or ""."""
	f = _deschideObisnuit(cale + ".meta")
	if f is None:
		return ""
	try:
		with f:
			randuri = f.read(4096).decode("utf-8", "replace").split("\n")
	except OSError:
		return ""
	return randuri[1].strip() if len(randuri) > 1 else ""


def _decodare(D=None):
	"""Components/HdsDecodare when the decoding program is on the receiver, otherwise None (DECODING, above)."""
	if D is None:
		try:
			from Components import HdsDecodare as D
		except ImportError:
			return None
	try:
		return D if D.exista() else None
	except Exception:
		return None


def citesteLista(dosar, alfabetic=False, F=None, D=None):
	"""Movies and recordings from the folder, with size, date, and where it left off. Reads disk: runs on the list
	thread (or on PC, in tests). None if the folder cannot be read."""
	F = _f(F)
	D = _decodare(D)
	try:
		nume_fisiere = os.listdir(dosar)
	except OSError as e:
		print("[HdsWebControl] filme: dosarul %s: %s" % (dosar, e))
		return None
	import stat as _stat
	candidati = []
	for nume in nume_fisiere:
		ext = _extensie(nume)
		if ext not in EXTENSII_FILME and ext != EXTENSIE_INREGISTRARE:
			continue
		cale = os.path.join(dosar, nume)
		try:
			st = os.stat(cale)
		except OSError:
			continue
		if not _stat.S_ISREG(st.st_mode):
			continue
		candidati.append((st.st_mtime, nume, ext, cale, st))
		if len(candidati) >= MAX_CANDIDATI:
			break
	# newest first: in a folder with more than MAX_FILME, the newest remain, not those that came first from
	# listdir (disk order); .meta and .cuts are read only for those kept
	candidati.sort(key=lambda x: -x[0])
	intrari = []
	for _mtime, nume, ext, cale, st in candidati[:MAX_FILME]:
		titlu = _titluInregistrare(cale) if ext == EXTENSIE_INREGISTRARE else ""
		loc = _locDinCuts(cale)
		intrari.append({
			"cale": _afisat(cale),
			"nume": titlu or _afisat(nume),
			"fel": ext.upper(),
			"marime": st.st_size,
			"data": int(st.st_mtime),
			"loc": loc // 90000 if loc is not None else None,
			"text_loc": F.textTimp(loc) if loc is not None else "",
		})
		if D is not None and ext == EXTENSIE_INREGISTRARE and D.deDecodat(cale):
			intrari[-1]["semn_decodare"] = _t(D.TXT_SEMN)
	if alfabetic:
		intrari.sort(key=lambda x: (x["nume"].lower(), -x["data"]))
	else:
		intrari.sort(key=lambda x: -x["data"])
	return intrari


def raspunsLista(intrari, dosar):
	if intrari is None:
		return {"result": False, "message": _t(TXT_DOSAR), "dosar": dosar, "filme": []}
	return {"result": True, "dosar": dosar, "filme": intrari}


def dateLista(cfg=None):
	from Components.HdsTasteRapide import profil_context, ETICHETE_TASTE
	return {"locuri": locuriFilme(cfg), "alfabetic": _alfabetic(cfg),
		"taste": profil_context("movie_list", config=cfg), "nume_taste": dict(ETICHETE_TASTE)}


def listaComanda(argumente, sesiune=None, cfg=None, M=None, centru=None, configfile=None):
	"""List operations use the same settings and move as the receiver screen."""
	c = _config(cfg)
	fa = argumente.get("fa", "")
	locuri = locuriFilme(cfg)
	if fa in ("dosar", "sortare"):
		if fa == "dosar":
			valoare = argumente.get("destinatie", "")
			if valoare not in locuri or not os.path.isdir(_caleDisc(valoare)):
				return {"result": False, "message": _t(TXT_DOSAR)}
			el = c.movielist.last_videodir
		else:
			if argumente.get("ordine") not in ("1", "2"):
				return {"result": False, "message": _t(TXT_COMANDA)}
			el = c.movielist.moviesort
			valoare = int(argumente["ordine"])
		el.value = valoare
		el.save()
		if configfile is None:
			from Components.config import configfile
		configfile.save()
		return dict(result=True, message=_t(TXT_SALVAT), **dateLista(cfg))
	cale = caleCeruta(argumente.get("cale", ""))
	if cale is None or not filmSubLocuri(_caleDisc(cale), [_caleDisc(x) for x in locuri]):
		return {"result": False, "message": _t(TXT_FILM_LIPSA)}
	if fa not in ("muta", "sterge"):
		return {"result": False, "message": _t(TXT_COMANDA)}
	if M is None:
		from Components import MovieList as M
	try:
		active = M.caiInregistrariActive(sesiune)
		if fa == "muta":
			destinatie = argumente.get("destinatie", "")
			if destinatie not in locuri:
				return {"result": False, "message": _t(TXT_DOSAR)}
			M.mutaInregistrarea(_caleDisc(cale), _caleDisc(destinatie), active=active)
		else:
			if argumente.get("confirmat") != "1":
				return {"result": False, "confirmare": True, "message": _t(TXT_CONFIRM_STERGE)}
			if os.path.realpath(_caleDisc(cale)) in [os.path.realpath(x) for x in active]:
				raise ValueError(_t(TXT_FILM_ACTIV))
			if centru is None:
				from enigma import eServiceCenter
				centru = eServiceCenter.getInstance()
			op = centru.offlineOperations(_referinta(cale))
			if op is None or op.deleteFromDisk(0):
				raise OSError(_t(TXT_STERGE_ESUAT))
	except (ValueError, OSError) as eroare:
		return {"result": False, "message": str(eroare)}
	return {"result": True, "message": _t(TXT_FACUT)}


def _alfabetic(cfg=None):
	try:
		return _config(cfg).movielist.moviesort.value == 1   # MovieList.SORT_ALPHANUMERIC
	except (AttributeError, KeyError):
		return False


class _FirLista(object):
	"""Reading the list on a separate thread, one by one; requests coming while it runs receive the same result. The
	result is handed to thread enigma2 via a eTimer (40 ms); after TERMEN_LISTA_S the response leaves with the slow disk
	message, and the thread finishes its work on its own."""

	def __init__(self):
		self.asteapta = []
		self.gata = None
		self.fir = None
		self.pornit = 0.0
		self.ceas = None

	def cere(self, dosar, alfabetic, F, dupa):
		import threading
		import time
		self.asteapta.append(dupa)
		if self.fir is None:
			self.gata = None
			self.pornit = time.monotonic()

			def _lucreaza():
				try:
					rez = citesteLista(dosar, alfabetic, F)
				except Exception as e:
					print("[HdsWebControl] filme: lista: %s" % e)
					rez = None
				self.gata = (dosar, rez)
			self.fir = threading.Thread(target=_lucreaza, name="HdsWebFilme", daemon=True)
			self.fir.start()
		if self.ceas is None:
			from enigma import eTimer
			self.ceas = eTimer()
			self.ceas.callback.append(self._verifica)
		if not self.ceas.isActive():
			self.ceas.start(40, False)

	def _verifica(self):
		import time
		gata = self.gata
		if gata is None and time.monotonic() - self.pornit < TERMEN_LISTA_S:
			return
		self.ceas.stop()
		asteapta, self.asteapta = self.asteapta, []
		if gata is None:
			rez = {"result": False, "message": _t(TXT_LISTA_INCETA), "filme": []}
		else:
			rez = raspunsLista(gata[1], gata[0])
			self.fir = None
		for dupa in asteapta:
			try:
				dupa(rez)
			except Exception as e:
				print("[HdsWebControl] filme: raspunsul listei: %s" % e)


_firLista = _FirLista()


# STARTING (/api/movies-start): any movie under the movie locations (locuriFilme: movie folders from settings,
# default folder and the current folder of the list on the TV), and from their subfolders, with the same guards as the
# folder of a recording placed from applications (dirname at /api/timeradd, aplicatii_web.dosarCerut and _root): absolute
# path text, no "..", no control characters, at most MAX_CALE; REAL path (after all links) under the real path of a location,
# and a location that is actually the root ("/") is not accepted; known extension also at the real path; a regular file.
# Previously, only a file directly from the list folder was accepted (night test 13-14.10: movies from
# /media/hdd/movie/filme-proba/ could not be started from web).

def locuriFilme(cfg=None):
	"""Movie locations, with "/" at the end, like recording locations in applications (temporizatoare_web._locations):
	config.movielist.videodirs, config.usage.default_path, plus the current folder of the movie list (dosarFilme)."""
	c = _config(cfg)
	try:
		lista = list(c.movielist.videodirs.value or [])
	except (AttributeError, KeyError, TypeError):
		lista = []
	try:
		lista.append(c.usage.default_path.value)
	except (AttributeError, KeyError):
		pass
	lista.append(dosarFilme(cfg))
	rez = []
	for x in lista:
		x = (x or "").strip() if isinstance(x, str) else ""
		if x and not x.endswith("/"):
			x += "/"
		if x and x not in rez:
			rez.append(x)
	return rez or ["/media/hdd/movie/"]


def caleCeruta(text):
	"""Path of a movie coming from a request, verified only as text (like aplicatii_web.dosarCerut): absolute, no "..",
	no \\x00 or other control characters, at most MAX_CALE. -> its text or None."""
	if not text or len(text) > MAX_CALE or any(ord(ch) < 0x20 or 0x7f <= ord(ch) <= 0x9f for ch in text):
		return None
	if not os.path.isabs(text) or ".." in text.replace("\\", "/").split("/"):
		return None
	return text


def filmSubLocuri(disc, locuri):
	"""Disk path of the movie: real path under the real path of a location (not "/"), known extension also at the
	real path, a regular file (like aplicatii_web._root and _openStream). -> True / False."""
	real = os.path.realpath(disc)
	ext = _extensie(os.path.basename(real))
	if ext not in EXTENSII_FILME and ext != EXTENSIE_INREGISTRARE:
		return False
	for loc in locuri:
		r = os.path.realpath(loc)
		if os.path.dirname(r) == r:
			continue
		if real.startswith(r.rstrip(os.sep) + os.sep):
			return os.path.isfile(real)
	return False


def porneste(argumente, sesiune=None, cfg=None, deschide=None, F=None):
	"""POST /api/movies-start: a movie from under the movie locations (STARTING, above), started on the TV. de_la=location
	resumes from where it left off, de_la=start starts from the beginning, without them the question on the TV remains as set."""
	cale = caleCeruta(argumente.get("cale", ""))
	ext = _extensie(cale or "")
	bun = cale is not None and (ext in EXTENSII_FILME or ext == EXTENSIE_INREGISTRARE)
	if bun:
		# For Python, the path passes through its bytes; for enigma2 (reference), it remains UTF-8 text.
		bun = filmSubLocuri(_caleDisc(cale), [_caleDisc(x) for x in locuriFilme(cfg)])
	if not bun:
		return {"result": False, "message": _t(TXT_FILM_LIPSA)}
	D = _decodare()
	if D is not None and ext == EXTENSIE_INREGISTRARE and D.deDecodat(_caleDisc(cale)):
		return {"result": False, "message": _t(D.TXT_PORNIRE)}
	mod = PORNIRI.get(argumente.get("de_la", ""))
	if deschide is None:
		deschide = deschideFilmul
	reusit, text = deschide(sesiune, cale, mod)
	return {"result": reusit, "message": _t(text)}


def _referinta(cale):
	from enigma import eServiceReference
	if _extensie(cale) == EXTENSIE_INREGISTRARE:
		# "%" and ":" encoded: constructor from text (service.cpp, decode) read them as %xx and path end (PCT0512A)
		return eServiceReference("1:0:0:0:0:0:0:0:0:0:" + cale.replace("%", "%25").replace(":", "%3a"))
	return eServiceReference(TIP_FILM, 0, cale)


_ceasuri = []


def _maiTarziu(ms, functie):
	from enigma import eTimer
	ceas = eTimer()

	def _bate():
		if ceas in _ceasuri:
			_ceasuri.remove(ceas)
		functie()
	ceas.callback.append(_bate)
	_ceasuri.append(ceas)
	ceas.start(ms, True)


def deschideFilmul(sesiune, cale, mod, dupaLista=False):
	"""On the TV: in the opened movie player, the movie changes; over the main bar, the player opens; the opened
	movie list closes first. Response to the resume prompt (mode) reaches hdsPornireFilm, linked to path.
	(success, text)."""
	if sesiune is None:
		return False, TXT_NU_MERGE
	from Screens.InfoBar import InfoBar, MoviePlayer
	dialog = sesiune.current_dialog
	if dialog.__class__.__name__ == "MovieSelection" and not dupaLista:
		dialog.close(None)
		_maiTarziu(400, lambda: deschideFilmul(sesiune, cale, mod, True))
		return True, TXT_PORNESTE
	ref = _referinta(cale)
	ales = (mod, cale) if mod else None
	if isinstance(dialog, MoviePlayer):
		dialog.hdsPornireFilm = ales
		dialog.movieSelected(ref)
	elif isinstance(dialog, InfoBar):
		# A recording has its signs at startup (prompt comes before open() returns), a movie after reading them on
		# its thread: response stays on the class as long as open() lasts, then on the window, if it didn't use it.
		MoviePlayer.hdsPornireFilm = ales
		try:
			player = sesiune.open(MoviePlayer, ref)
		finally:
			MoviePlayer.hdsPornireFilm = None
		if ales and "hdsPornireFilm" not in player.__dict__:
			player.hdsPornireFilm = ales
	else:
		if dupaLista:
			print("[HdsWebControl] filme: dupa inchiderea listei e deschis %s" % dialog.__class__.__name__)
		return False, TXT_ALT_ECRAN
	try:
		from Components.config import config
		config.movielist.hds_ultimul_film.value = ref.toString()
		config.movielist.hds_ultimul_film.save()
	except (AttributeError, KeyError):
		pass
	return True, TXT_PORNESTE


def argumente(request):
	"""Request arguments as text: {key: text}, no token; only known keys."""
	permise = set(x[0] for x in SETARI) | set(("fa", "secunde", "cale", "de_la", "destinatie", "confirmat", "ordine", "id", "channel", "tine"))
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie not in permise:
			continue
		v = (valori or [b""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez[cheie] = str(v).strip()
	return rez


def softwareStare(sesiune=None):
	from Components import HdsSoftwareVideo
	return dict(result=True, **HdsSoftwareVideo.state(sesiune)) if sesiune else {"result": False}


def softwareAlege(argumente, sesiune=None):
	from Components import HdsSoftwareVideo
	if not sesiune or argumente.get("fa") not in ("play", "lower", "stop", "reset") or argumente.get("tine", "0") not in ("0", "1"):
		return {"result": False, "message": _t(N_("Invalid software playback choice."))}
	state = HdsSoftwareVideo.state(sesiune)
	if argumente.get("channel") != state.get("channel") or (argumente["fa"] != "reset" and (not state.get("pending") or argumente.get("id") != state.get("id"))):
		return {"result": False, "message": _t(N_("The channel changed. Read the current choice again."))}
	result = HdsSoftwareVideo.choose(sesiune, argumente["fa"], argumente.get("tine") == "1", choice_id=argumente.get("id"))
	return {"result": result, "message": "" if result else _t(N_("The channel changed. Read the current choice again."))}


def rute(baza, resource, sesiune=None, NOT_DONE_YET=None):
	"""Resources: ({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py; `sesiune` is a
	function that provides the enigma2 session; with NOT_DONE_YET (twisted.web.server) the movie list is read on a thread and
	the response leaves at the end, without it (PC tests) on the spot."""

	def _ses():
		try:
			return sesiune() if sesiune is not None else None
		except Exception:
			return None

	class StareResource(baza):
		"""GET /api/movies: read-only."""

		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(_ses()))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class SoftwareStareResource(baza):
		def render_GET(self, request):
			return self._raspunde(request, softwareStare(_ses()))

	class ListaResource(baza):
		"""GET /api/movies-list: read-only; disk is read on the list thread."""

		def render_GET(self, request):
			try:
				dosar = dosarFilme()
				alfabetic = _alfabetic()
				date = dateLista()
				if NOT_DONE_YET is None:
					return self._raspunde(request, dict(raspunsLista(citesteLista(dosar, alfabetic), dosar), **date))
				obiect = self

				def _trimite(rez):
					rez.update(date)
					try:
						request.write(obiect._raspunde(request, rez))
						request.finish()
					except Exception as e:
						print("[HdsWebControl] filme: raspunsul listei nu a plecat: %s" % e)
				_firLista.cere(dosar, alfabetic, _f(), _trimite)
				return NOT_DONE_YET
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class _Schimba(baza):
		schimbaCeva = True
		lucru = None

		def render_POST(self, request):
			try:
				return self._raspunde(request, type(self).lucru(argumente(request), sesiune=_ses()))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class ComandaResource(_Schimba):
		lucru = staticmethod(comanda)

	class SeteazaResource(_Schimba):
		lucru = staticmethod(seteaza)

	class PornesteResource(_Schimba):
		lucru = staticmethod(porneste)

	class ListaComandaResource(_Schimba):
		lucru = staticmethod(listaComanda)

	class SoftwareAlegeResource(_Schimba):
		lucru = staticmethod(softwareAlege)

	class PaginaResource(resource.Resource):
		"""GET /movies: "Now Playing" page."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {
		b"filme-software": SoftwareStareResource(),
		b"filme-software-alege": SoftwareAlegeResource(),
		b"movies": StareResource(),
		b"movies-command": ComandaResource(),
		b"movies-set": SeteazaResource(),
		b"movies-list": ListaResource(),
		b"movies-start": PornesteResource(),
		b"movies-list-command": ListaComandaResource(),
	}
	return api, PaginaResource()


def pagina(request):
	"""Same gate as /languages."""
	from . import plugin as P
	if not P._esteAdresaLocala(P._adresaClient(request)):
		request.setResponseCode(403)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
	P._anteteHtml(request)
	if P.PARAM_JETON in request.args and P._jetonValid(request):
		config_pagina = P._configPanou("", P._jetonConfigurat(), "")
	else:
		secret, browser = P._sesiuneDinCerere(request)
		if browser is None:
			return P._PAGINA_ASOCIERE.encode("utf-8")
		config_pagina = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
	return pagina_text(P._STIL_COMUN, config_pagina).encode("utf-8", "replace")


def _drumMeniu(id_intrare):
	"""Path from TV to screen (meniu_web.drumHtml); module loaded alone, without package (tests from PC),
	has no menu, so it remains "Menu"."""
	try:
		from .meniu_web import drumHtml
	except ImportError:
		return "Meniu"
	return drumHtml(id_intrare)


def pagina_text(stil, config_pagina):
	return _traducePagina(PAGINA).replace("__STIL_COMUN__", stil).replace("__CONFIG__",
		config_pagina).replace("__DRUM_MENIU__",
		_drumMeniu("usage_setup"))


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Filmul de acum</title>
<style>__STIL_COMUN__
  main{max-width:820px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  h2{font-size:.95rem;margin:0 0 10px;color:var(--text-slab);text-transform:uppercase;letter-spacing:.04em;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  #softwareRemember{width:auto;min-height:0;}
  #softwareChoice label{display:block;min-height:44px;line-height:44px;}
  .rand{display:grid;grid-template-columns:1fr minmax(160px,300px);gap:10px;align-items:center;padding:8px 0;border-bottom:1px solid var(--bordura);}
  .rand:last-child{border-bottom:0;}
  select,input{min-height:44px;padding:8px 10px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;width:100%;box-sizing:border-box;}
  button{min-height:44px;padding:8px 14px;border-radius:8px;border:1px solid var(--bordura);background:#242a33;color:var(--text);font:inherit;cursor:pointer;}
  button.verde{background:var(--verde);border-color:var(--verde);color:#fff;}
  button:disabled{opacity:.5;cursor:default;}
  .nume{font-size:1.05rem;font-weight:600;word-break:break-word;margin:0 0 4px;}
  .stare{color:var(--text-slab);font-size:.92rem;margin:0 0 10px;}
  .bara{height:10px;border-radius:5px;background:#0f1216;border:1px solid var(--bordura);overflow:hidden;margin:6px 0 4px;}
  .bara div{height:100%;width:0;background:var(--albastru);}
  .bara{cursor:pointer;}
  .bara.tinta div{background:var(--galben,#f5b83d);}
  #tinta{border:1px solid var(--bordura);border-radius:8px;padding:10px 12px;margin:10px 0 0;}
  #tinta b{font-size:1.4rem;}
  .timp{display:flex;justify-content:space-between;font-size:.9rem;color:var(--text-slab);}
  .butoane{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px;}
  .butoane button{flex:1 1 auto;}
  .sari{display:grid;grid-template-columns:1fr auto;gap:8px;margin-top:12px;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:6px 0 0;line-height:1.45;}
  .refuz{border:1px solid #8a3a30;background:#2a1714;border-radius:8px;padding:10px 12px;margin:0 0 10px;line-height:1.45;}
  .refuz .tehnic{color:var(--text-slab);font-size:.8rem;margin-top:4px;word-break:break-word;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
  .ascuns{display:none;}
  .film{padding:10px 0;border-bottom:1px solid var(--bordura);}
  .film:last-child{border-bottom:0;}
  .film .detalii{color:var(--text-slab);font-size:.85rem;margin:2px 0 0;}
  .film .butoane{margin-top:8px;}
  .film .butoane button{flex:0 1 auto;min-width:150px;}
  @media (max-width:560px){ .rand{grid-template-columns:1fr;} }
</style>
</head>
<body>
<main>
<h1>Filmul de acum</h1>
<section class="card ascuns" id="softwareVideo">
  <h2>Imagine decodată de procesor</h2>
  <p id="softwareText"></p>
  <div id="softwareChoice">
    <label><input type="checkbox" id="softwareRemember"> Ține minte pentru acest canal</label>
    <div class="butoane">
      <button type="button" data-software="play">Redă așa, sacadat</button>
      <button type="button" data-software="lower">Redă la rezoluție mai mică (576p)</button>
      <button type="button" data-software="stop">Nu reda canalul</button>
    </div>
  </div>
  <button type="button" id="softwareReset" data-software="reset">Întreabă din nou pentru acest canal</button>
</section>
<p><a id="editorMarcaje" href="/image-features?id=marcaje">Editor marcaje</a></p>
<p class="mesaj" id="incarcare">Se citește filmul...</p>
<div id="continut" class="ascuns">
  <section class="card">
    <h2>Filmul</h2>
    <p class="nota" id="faraFilm">Niciun film nu merge acum. Pornește unul din lista de mai jos sau de pe televizor, din lista de filme.</p>
    <div id="film" class="ascuns">
      <div class="refuz ascuns" id="refuz"><div id="refuzText"></div><div class="tehnic" id="refuzTehnic"></div></div>
      <p class="nume" id="nume"></p>
      <p class="stare" id="stare"></p>
      <div class="bara" id="baraFilm"><div id="progres"></div></div>
      <div class="timp"><span id="pozitie"></span><span id="lungime"></span></div>
      <div id="tinta" class="ascuns"><b id="tintaLoc"></b> <span id="tintaViteza"></span>
        <div class="butoane"><button type="button" class="verde" id="bMergi" data-fa="mergi"></button><button type="button" id="bRamai" data-fa="ramai"></button></div>
      </div>
      <div class="butoane">
        <button type="button" data-fa="inapoi" id="bInapoi" title="Derulare înapoi, ca tasta &lt;&lt;">&lt;&lt; Înapoi</button>
        <button type="button" data-fa="salt" data-s="-60">−1 min</button>
        <button type="button" data-fa="salt" data-s="-10">−10 s</button>
        <button type="button" id="bPauza">Pune pauză</button>
        <button type="button" data-fa="salt" data-s="10">+10 s</button>
        <button type="button" data-fa="salt" data-s="60">+1 min</button>
        <button type="button" data-fa="inainte" id="bInainte" title="Derulare înainte, ca tasta &gt;&gt;">Înainte &gt;&gt;</button>
        <button type="button" data-fa="stop" id="bStop">Stop</button>
        <button type="button" data-fa="subtitrari">SUBT scurt</button>
        <button type="button" data-fa="subtitrari-lista">SUBT lung</button>
      </div>
      <div class="sari">
        <input type="text" id="la" inputmode="numeric" placeholder="Sari la, de exemplu 1:05:30" aria-label="Sari la">
        <button type="button" id="bLa">Sari</button>
      </div>
      <p class="nota" id="loc"></p>
      <p class="nota" id="formate"></p>
    </div>
    <p class="mesaj" id="mesaj"></p>
  </section>
  <section class="card">
    <h2>Filmele din dosar</h2>
    <p class="nota" id="dosar">Aceleași filme ca în lista de filme de pe televizor.</p>
    <p class="nota" id="tasteFilme"></p>
    <div class="rand"><label for="locFilme">Dosar / marcaje</label><select id="locFilme"></select></div>
    <div class="rand"><label for="sortFilme">Sortare</label><select id="sortFilme"><option value="2">Cele mai noi</option><option value="1">Alfabetic</option></select></div>
    <div id="listaFilme"></div>
    <div class="butoane"><button type="button" id="bLista">Citește lista din nou</button></div>
    <p class="mesaj" id="mesajLista"></p>
  </section>
  <section class="card">
    <h2>Setările filmelor</h2>
    <div id="randuri"></div>
    <div class="butoane"><button type="button" class="verde" id="salveaza">Salvează</button></div>
    <p class="mesaj" id="mesajSetari"></p>
    <p class="nota">Aceleași setări sunt pe televizor, în __DRUM_MENIU__ (cu nivelul de meniu Expert). Locul unde ai rămas se ține minte lângă film, în fișierul cu același nume și terminația .cuts, numai după primul minut și dacă stick-ul sau discul se poate scrie.</p>
  </section>
</div>
</main>
<script>
var CFG = __CONFIG__;
var DATE = null;
var LISTA = null;
var SCHIMBAT = false;
var CEAS_TINTA = 0;
function $(id){ return document.getElementById(id); }
function el(tag, cls, text){ var e = document.createElement(tag); if(cls){ e.className = cls; } if(text !== undefined){ e.textContent = text; } return e; }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
$("editorMarcaje").href=adresa("/image-features?id=marcaje");
function cerere(cale, metoda, date){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  if(date){
    optiuni.headers["Content-Type"] = "application/x-www-form-urlencoded";
    optiuni.body = date.toString();
  }
  return fetch(adresa(cale), optiuni).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
    return r.json().catch(function(){ return {result: false, message: "Receptorul a răspuns neașteptat (HTTP " + r.status + ")."}; });
  });
}
function mesaj(unde, text, eroare){ var m = $(unde); m.textContent = text || ""; m.classList.toggle("eroare", !!eroare); }
function secunde(text){
  var p = String(text || "").trim().split(":"), s = 0;
  if(!p.length || p.length > 3){ return null; }
  for(var i = 0; i < p.length; i++){
    if(!/^\\d+$/.test(p[i])){ return null; }
    s = s * 60 + parseInt(p[i], 10);
  }
  return s;
}
function arataFilm(f){
  $("faraFilm").classList.toggle("ascuns", !!f);
  $("film").classList.toggle("ascuns", !f);
  if(!f){ return; }
  $("nume").textContent = f.nume;
  $("stare").textContent = f.stare;
  $("pozitie").textContent = f.text_pozitie;
  $("lungime").textContent = f.text_lungime;
  var t = f.tinta, loc = t ? t.loc : f.pozitie;
  $("progres").style.width = (f.lungime && loc !== null) ? Math.min(100, Math.round(1000 * loc / f.lungime) / 10) + "%" : "0";
  $("baraFilm").classList.toggle("tinta", !!t);
  $("tinta").classList.toggle("ascuns", !t);
  if(t){ $("tintaLoc").textContent = t.text; $("tintaViteza").textContent = t.viteza; $("bMergi").textContent = t.mergi; $("bRamai").textContent = t.ramai; }
  clearTimeout(CEAS_TINTA); if(t){ CEAS_TINTA = setTimeout(function(){ citeste(false); }, 400); }
  $("bPauza").textContent = f.pauza ? "Redă" : "Pune pauză";
  Array.prototype.forEach.call(document.querySelectorAll("#film button, #film input"), function(b){ b.disabled = !!f.oprit; });
  $("bInainte").disabled = !f.derulare;
  $("bInapoi").disabled = !f.derulare;
  $("loc").textContent = f.text_loc ? ("Locul ținut minte pentru film: " + f.text_loc + ".") : "";
  var formate = [];
  if(f.imagine){ formate.push("imagine " + f.imagine); }
  if(f.sunet){ formate.push("sunet " + f.sunet); }
  $("formate").textContent = formate.length ? ("Formatul: " + formate.join(", ") + ".") : "";
  if(f.ajutor_formate){ $("formate").textContent += " " + f.ajutor_formate; }
  var r = f.refuz;
  $("refuz").classList.toggle("ascuns", !r);
  if(r){
    $("refuzText").textContent = r.titlu + (r.detaliu ? " " + r.detaliu : "");
    $("refuzTehnic").textContent = r.tehnic || "";
  }
}
function setariDiferite(d){
  return (d.ordine || []).some(function(n){ var s = $("s_" + n); return !s || s.value !== d.setari[n].valoare; });
}
function areFocus(){ var a = document.activeElement; return !!(a && a.tagName === "SELECT"); }
function arataSetari(d){
  var c = $("randuri"); c.textContent = "";
  (d.ordine || []).forEach(function(n){
    var s = d.setari[n];
    var rand = el("div", "rand");
    var l = el("label", "", s.eticheta); l.setAttribute("for", "s_" + n);
    var sel = el("select"); sel.id = "s_" + n;
    (s.alegeri || []).forEach(function(a){ var o = el("option", "", a[1]); o.value = a[0]; sel.appendChild(o); });
    sel.value = s.valoare;
    sel.addEventListener("change", function(){ SCHIMBAT = true; });
    rand.appendChild(l); rand.appendChild(sel); c.appendChild(rand);
  });
  SCHIMBAT = false;
}
function arata(d, cuSetari){
  DATE = d;
  arataFilm(d.film);
  // listele de alegere se refac numai cand pe receptor s-a schimbat ceva si omul nu lucreaza in ele
  if(cuSetari || (!SCHIMBAT && !areFocus() && setariDiferite(d))){ arataSetari(d); }
}
function citeste(cuSetari){
  return cerere("/api/movies").then(function(d){
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi filmul."; return; }
    $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
    arata(d, cuSetari);
  }).catch(function(){ $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă este pornit și în aceeași rețea."; });
}
function trimite(cale, valori, cuSetari, unde){
  var q = new URLSearchParams();
  Object.keys(valori).forEach(function(k){ q.set(k, valori[k]); });
  mesaj(unde, "Se trimite...");
  return cerere(cale, "POST", q).then(function(d){
    mesaj(unde, d.message, !d.result);
    if(d.setari){ arata(d, cuSetari && d.result); }
    return d;
  }).catch(function(){ mesaj(unde, "Receptorul nu răspunde.", true); });
}
function marime(o){ return o >= 1e10 ? Math.round(o / 1e9) + " GB" : Math.max(1, Math.round(o / 1e6)) + " MB"; }
function data(s){
  var d = new Date(s * 1000);
  function doua(n){ return (n < 10 ? "0" : "") + n; }
  return doua(d.getDate()) + "." + doua(d.getMonth() + 1) + "." + d.getFullYear() + " " + doua(d.getHours()) + ":" + doua(d.getMinutes());
}
function pornesteFilm(f, deLa){
  var v = {cale: f.cale};
  if(deLa){ v.de_la = deLa; }
  trimite("/api/movies-start", v, false, "mesajLista").then(function(){ setTimeout(function(){ citeste(false); }, 1500); });
}
function randFilm(f){
  var r = el("div", "film");
  r.appendChild(el("p", "nume", f.nume));
  r.appendChild(el("p", "detalii", [f.fel, marime(f.marime), data(f.data)].join(" · ")));
  if(f.text_loc){ r.appendChild(el("p", "detalii", "Ai rămas la " + f.text_loc + ".")); }
  if(f.semn_decodare){ r.appendChild(el("p", "detalii", f.semn_decodare)); }
  var b = el("div", "butoane");
  if(f.text_loc){
    var reia = el("button", "verde", "Reia de la " + f.text_loc); reia.type = "button";
    reia.addEventListener("click", function(){ pornesteFilm(f, "loc"); });
    var inceput = el("button", "", "De la început"); inceput.type = "button";
    inceput.addEventListener("click", function(){ pornesteFilm(f, "inceput"); });
    b.appendChild(reia); b.appendChild(inceput);
  } else {
    var porn = el("button", "verde", "Pornește"); porn.type = "button";
    porn.addEventListener("click", function(){ pornesteFilm(f, ""); });
    b.appendChild(porn);
  }
  var sterge = el("button", "rosu", "Șterge"); sterge.type = "button";
  sterge.addEventListener("click", function(){
    if(!window.confirm("Ștergi filmul și fișierele asociate?" + " " + f.nume)){ return; }
    trimite("/api/movies-list-command", {fa:"sterge", cale:f.cale, confirmat:"1"}, false, "mesajLista")
      .then(function(d){ if(d && d.result){ citesteLista(); } });
  });
  b.appendChild(sterge);
  var destinatie = el("select"); destinatie.setAttribute("aria-label", "Destinația filmului");
  (LISTA.locuri || []).forEach(function(loc){ var o = el("option", "", loc); o.value = loc; destinatie.appendChild(o); });
  b.appendChild(destinatie);
  var muta = el("button", "verde", "Mută"); muta.type = "button";
  muta.addEventListener("click", function(){
    trimite("/api/movies-list-command", {fa:"muta", cale:f.cale, destinatie:destinatie.value}, false, "mesajLista")
      .then(function(d){ if(d && d.result){ citesteLista(); } });
  });
  b.appendChild(muta);
  r.appendChild(b);
  return r;
}
function citesteLista(){
  mesaj("mesajLista", "Se citește lista...");
  $("bLista").disabled = true;
  return cerere("/api/movies-list").then(function(d){
    LISTA = d;
    $("bLista").disabled = false;
    var c = $("listaFilme"); c.textContent = "";
    if(d.dosar){ $("dosar").textContent = "Dosarul " + d.dosar + ", ca în lista de filme de pe televizor."; }
    if(!d.result){ mesaj("mesajLista", d.message || "Lista nu se poate citi.", true); return; }
    var loc = $("locFilme"); loc.textContent = "";
    (d.locuri || []).forEach(function(l){ var o = el("option", "", l); o.value = l; loc.appendChild(o); });
    loc.value = d.dosar; $("sortFilme").value = d.alfabetic ? "1" : "2";
    $("tasteFilme").textContent = (d.taste || []).filter(function(r){ return ["red","green","yellow","blue"].indexOf(r.key) >= 0; })
      .map(function(r){ return (d.nume_taste[r.key] || r.key.toUpperCase()) + ": " + r.text_short; }).join(". ");
    (d.filme || []).forEach(function(f){ c.appendChild(randFilm(f)); });
    mesaj("mesajLista", (d.filme || []).length ? "" : "Dosarul nu are filme.");
  }).catch(function(){ $("bLista").disabled = false; mesaj("mesajLista", "Receptorul nu răspunde.", true); });
}
Array.prototype.forEach.call(document.querySelectorAll("button[data-fa]"), function(b){
  b.addEventListener("click", function(){
    var v = {fa: b.getAttribute("data-fa")};
    if(b.getAttribute("data-s")){ v.secunde = b.getAttribute("data-s"); }
    trimite("/api/movies-command", v, false, "mesaj");
  });
});
$("baraFilm").addEventListener("click", function(e){
  var f = DATE && DATE.film, r = this.getBoundingClientRect();
  if(!f || !f.lungime || f.oprit){ return; }
  trimite("/api/movies-command", {fa: "la", secunde: String(Math.max(0, Math.min(f.lungime - 3, Math.round(f.lungime * (e.clientX - r.left) / r.width))))}, false, "mesaj");
});
$("bPauza").addEventListener("click", function(){
  trimite("/api/movies-command", {fa: (DATE && DATE.film && DATE.film.pauza) ? "redare" : "pauza"}, false, "mesaj");
});
$("bLa").addEventListener("click", function(){
  var s = secunde($("la").value);
  if(s === null){ mesaj("mesaj", "Scrie locul ca minute:secunde sau ore:minute:secunde, de exemplu 1:05:30.", true); return; }
  trimite("/api/movies-command", {fa: "la", secunde: String(s)}, false, "mesaj");
});
$("salveaza").addEventListener("click", function(){
  var v = {};
  (DATE.ordine || []).forEach(function(n){ var s = $("s_" + n); if(s){ v[n] = s.value; } });
  trimite("/api/movies-set", v, true, "mesajSetari");
});
$("bLista").addEventListener("click", citesteLista);
$("locFilme").addEventListener("change", function(){ trimite("/api/movies-list-command", {fa:"dosar", destinatie:this.value}, false, "mesajLista").then(citesteLista); });
$("sortFilme").addEventListener("change", function(){ trimite("/api/movies-list-command", {fa:"sortare", ordine:this.value}, false, "mesajLista").then(citesteLista); });
var softwareData = {};
function software(){
  return cerere("/api/filme-software").then(function(d){
    softwareData = d;
    $("softwareVideo").classList.toggle("ascuns", !d.pending && !d.active && !d.remembered);
    $("softwareChoice").classList.toggle("ascuns", !d.pending);
    $("softwareReset").classList.toggle("ascuns", !d.remembered && !d.active);
    $("softwareText").textContent = d.text || (d.active ? "Imaginea se decodează prin procesor la %sp și poate merge sacadat.".replace("%s", String(d.output_height || 720)) : "Alegerea de redare este păstrată pentru acest canal.");
  }).catch(function(){});
}
Array.prototype.forEach.call(document.querySelectorAll("[data-software]"), function(button){
  button.addEventListener("click", function(){
    var data = new URLSearchParams();
    data.set("fa", button.getAttribute("data-software"));
    data.set("tine", $("softwareRemember").checked ? "1" : "0");
    data.set("id", softwareData.id || ""); data.set("channel", softwareData.channel || "");
    cerere("/api/filme-software-alege", "POST", data).then(function(d){
      if(d.result){ software(); }else{ $("softwareText").textContent = d.message || "The channel changed. Read the current choice again."; }
    });
  });
});
citeste(true).then(citesteLista); software();
setInterval(function(){ citeste(false); software(); }, 2000);
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- page translation
# Template texts above, translated on request into the receiver's language (traducere_pagini.py). A new or
# changed text in the template is written here too (web page text test requests it).
TEXTE_PAGINA = {
	"html": (
		N_("Filmul de acum"),
		N_("Editor marcaje"),
		N_("Se citește filmul..."),
		N_("Filmul"),
		N_("Niciun film nu merge acum. Pornește unul din lista de mai jos sau de pe televizor, din lista de "
			"filme."),
		N_("&lt;&lt; Înapoi"),
		N_("−1 min"),
		N_("Pune pauză"),
		N_("+1 min"),
		N_("Înainte &gt;&gt;"),
		N_("Sari"),
		N_("Filmele din dosar"),
		N_("Aceleași filme ca în lista de filme de pe televizor."),
		N_("Citește lista din nou"),
		N_("Setările filmelor"),
		N_("Salvează"),
		N_("Aceleași setări sunt pe televizor, în __DRUM_MENIU__ (cu nivelul de meniu Expert). Locul unde "
			"ai rămas se ține minte lângă film, în fișierul cu același nume și terminația .cuts, numai după "
			"primul minut și dacă stick-ul sau discul se poate scrie."),
		N_("Derulare înapoi, ca tasta &lt;&lt;"),
		N_("Derulare înainte, ca tasta &gt;&gt;"),
		N_("Sari la, de exemplu 1:05:30"),
		N_("Sari la"),
	),
	"js": (
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("Redă"),
		N_("Pune pauză"),
		N_("Locul ținut minte pentru film:"),
		N_("Formatul:"),
		N_("Receptorul nu a putut citi filmul."),
		N_("Receptorul nu răspunde. Verifică dacă este pornit și în aceeași rețea."),
		N_("Se trimite..."),
		N_("Receptorul nu răspunde."),
		N_("Ai rămas la"),
		N_("Reia de la"),
		N_("De la început"),
		N_("Pornește"),
		N_("Se citește lista..."),
		N_("Dosarul"),
		N_(", ca în lista de filme de pe televizor."),
		N_("Lista nu se poate citi."),
		N_("Dosarul nu are filme."),
		N_("Scrie locul ca minute:secunde sau ore:minute:secunde, de exemplu 1:05:30."),
	),
}


TEXTE_PAGINA["html"] += (
	N_("Imagine decodată de procesor"), N_("Ține minte pentru acest canal"),
	N_("Redă așa, sacadat"), N_("Redă la rezoluție mai mică (576p)"), N_("Nu reda canalul"),
	N_("Întreabă din nou pentru acest canal"),
	N_("Stop"), N_("Dosar / marcaje"), N_("Sortare"), N_("Cele mai noi"), N_("Alfabetic"),
	N_("SUBT scurt"), N_("SUBT lung"),
)
TEXTE_PAGINA["js"] += (
	N_("Imaginea se decodează prin procesor la %sp și poate merge sacadat."),
	N_("Alegerea de redare este păstrată pentru acest canal."),
	N_("The channel changed. Read the current choice again."),
	N_("Șterge"), N_("Mută"), N_("Destinația filmului"), N_("Ștergi filmul și fișierele asociate?"),
)


def _traducePagina(sablon, fel="pagina"):
	"""Template in the receiver's language; without HdsWebControl package (PC tests), the template as is."""
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
# ---------------------------------------------------------------- end of page translation
