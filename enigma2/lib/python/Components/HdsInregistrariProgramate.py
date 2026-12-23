# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsInregistrariProgramate.py: list of scheduled recordings (timers in RecordTimer), its texts, and the
# location of recordings with free space, in one place.
#
# Used by the "Scheduled Recordings" screen (Screens/TimerEdit.py, TimerEditList) and the web
# page (Plugins/Extensions/HdsWebControl/temporizatoare_web.py): same list order, same state, same details, same
# location, and same free space, with the same texts.
#
# Order: by start time; with config.usage.timerlist_finished_timer_position = "at the end", finished ones
# (processed or in StateEnded state) move to the tail, still by start time.
#
# "Not starting" state: a recording still waiting (StateWaiting / StatePrepared) at PRAG_NU_POATE seconds after the
# start time and whose log (RecordTimerEntry.log) has, after the last success, a failed attempt. The cause comes
# from the log code (17 no disk, 1 no tuner, 2 / 4 / 7 preparation, 13 starting).
#
# Location of a specific recording: its folder, as in RecordTimerEntry.calculateFilename (its timer folder or, without
# it, config.usage.default_path). If the location is a real disk, Components/HdsStocare.py says so (verificaDisc: not
# RAM, not internal memory, minimum size). Reading touches the disk (/proc/mounts, stat, statvfs; on a FAT stick the
# first free space read can traverse the entire FAT table, whole seconds), so it runs on a separate thread: cereLoc()
# starts the thread and returns what is already known (or None); a recording window asks again from a eTimer. Results
# are kept for VARSTA_MAXIMA_LOC seconds; at most one reading thread per location.
#
# Location of NEW recordings (TV list and web page, stareLocNou): same logic and same texts as the "Recording
# location" screen and /storage page (Components/HdsLocInregistrari.py: connected disks, "Use <disk> for
# recordings", disk chosen automatically at first recording, prompt when there are more); without that
# module, the reading above. textLocProgramare: same location, in short, in a web scheduling response.
#
# Also here, so the screen and web page do the same thing: default times for a new recording,
# stopping a running repeated recording (the three choices), recording window fields applied with
# overlap check (modify), and log texts in plain language (textJurnal).
#
# The file imports nothing from enigma2 on load: PC probes provide the lists, config, and their reader.

import os
import re
import threading
import time

STARE_ASTEAPTA = "asteapta"
STARE_INCEPE = "incepe"
STARE_INREGISTREAZA = "inregistreaza"
STARE_COMUTAT = "comutat"
STARE_TERMINATA = "terminata"
STARE_OPRITA = "oprita"
STARE_NU_POATE = "nu_poate"

# states from timer.TimerEntry (StateWaiting, StatePrepared, StateRunning, StateEnded)
_ASTEAPTA, _PREGATIT, _RULEAZA, _TERMINAT = 0, 1, 2, 3

# RecordTimer.AFTEREVENT: NONE, STANDBY, DEEPSTANDBY, AUTO
DUPA_NIMIC, DUPA_ASTEPTARE, DUPA_OPRIRE, DUPA_AUTOMAT = 0, 1, 2, 3

# a switching timer without an end time has the end equal to the start (rounding differences under 4 s)
PRAG_FARA_SFARSIT = 4

# how long (seconds) a location reading is good; after that, the next request starts a new reading
VARSTA_MAXIMA_LOC = 30

# the third row of details (state and program description) fits on a single row of the box (1712 px, HdsRegular 28):
# description receives what remains after the state text, the rest is cut with "…"
MAX_RAND_STARE = 125
MAX_DESCRIERE = 110
MIN_DESCRIERE = 30

# seconds after the start time from which a recording that is still waiting and has a failed attempt "does not start"
PRAG_NU_POATE = 30

# a new recording without a program from the guide: starts in INCEPE_PESTE_S and lasts DURATA_IMPLICITA_S (TV and web)
INCEPE_PESTE_S = 5 * 60
DURATA_IMPLICITA_S = 60 * 60

# codes from the timer log (RecordTimer.RecordTimerEntry.log)
COD_FARA_DISC = 17
# "Decode later" (RecordTimer.tryPrepare, Components/HdsDecodare.py)
COD_DECODARE = 18
COD_FARA_CANAL = 1
COD_PREGATIRE = (2, 4, 7)
COD_PORNIRE = 13
# after one of these the attempt succeeded (prepared, started, stopped at the end)
COD_REUSITA = (6, 11, 12)

# choices on the TV (and web) for a repeating recording that is currently running
ALEGERE_ACUM = "stoponlycurrent"
ALEGERE_TOT = "stopall"
ALEGERE_VIITOR = "stoponlycoming"
ALEGERI_REPETATA = (ALEGERE_ACUM, ALEGERE_TOT, ALEGERE_VIITOR)


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: table texts are translated upon use."""
	return text


# day names already exist in translations (Screens/TimerEntry.py uses them for "chosen days")
ZILE = (N_("Monday"), N_("Tuesday"), N_("Wednesday"), N_("Thursday"), N_("Friday"), N_("Saturday"), N_("Sunday"))

# same texts as the state in list rows (Components/TimerList.py), so the row and details say the same
TEXTE_STARE = {
	STARE_ASTEAPTA: N_("waiting"),
	STARE_INCEPE: N_("about to start"),
	STARE_INREGISTREAZA: N_("recording..."),
	STARE_COMUTAT: N_("zapped"),
	STARE_TERMINATA: N_("done!"),
	STARE_OPRITA: N_("disabled"),
	STARE_NU_POATE: N_("nu pornește"),
}

TEXTE_DUPA = {
	DUPA_NIMIC: N_("nu face nimic"),
	DUPA_ASTEPTARE: N_("trece în așteptare"),
	DUPA_OPRIRE: N_("se oprește de tot"),
	DUPA_AUTOMAT: N_("revine cum era înainte"),
}


# ------------------------------------------------------------------ list

def _terminateLaSfarsit():
	try:
		from Components.config import config
		return bool(config.usage.timerlist_finished_timer_position.index)
	except Exception:
		return False


def _terminat(t, procesat):
	return procesat or getattr(t, "state", _ASTEAPTA) == _TERMINAT


def terminat(t, procesat):
	"""Processed or in StateEnded state."""
	return _terminat(t, procesat)


def ordonate(active, procesate, terminate_la_sfarsit=False):
	"""[(timer, processed)] in screen order: by start time; with terminate_la_sfarsit, those finished at
	the end (also by start time)."""
	lista = [(t, False) for t in active] + [(t, True) for t in procesate]
	if terminate_la_sfarsit:
		lista.sort(key=lambda x: (_terminat(x[0], x[1]), int(x[0].begin)))
	else:
		lista.sort(key=lambda x: int(x[0].begin))
	return lista


def listaDin(rt, terminate_la_sfarsit=None):
	"""Screen list from the given RecordTimer (session.nav.RecordTimer)."""
	if terminate_la_sfarsit is None:
		terminate_la_sfarsit = _terminateLaSfarsit()
	return ordonate(list(rt.timer_list), list(rt.processed_timers), terminate_la_sfarsit)


def areTerminate(lista):
	"""There is at least one finished and started one in the list (what would delete "Delete finished", RecordTimer.cleanup)."""
	for t, procesat in lista:
		if procesat and not getattr(t, "disabled", False):
			return True
	return False


def cauzaNuPoate(t):
	"""Why the recording does not start (short text) or None: from the log, after the last success, the clearest
	cause (no disk, then no tuner, then start, then preparation)."""
	coduri = set()
	for intrare in reversed(list(getattr(t, "log_entries", None) or [])):
		try:
			cod, mesaj = int(intrare[1]), str(intrare[2])
		except (IndexError, TypeError, ValueError):
			continue
		if cod in COD_REUSITA:
			break
		if cod == COD_PORNIRE and not mesaj.startswith("start record"):
			continue
		coduri.add(cod)
	if COD_FARA_DISC in coduri:
		return _("nu am unde să înregistrez")
	if COD_FARA_CANAL in coduri:
		return _("niciun tuner nu poate recepționa canalul")
	if COD_PORNIRE in coduri:
		return _("înregistrarea nu a putut porni")
	if coduri & set(COD_PREGATIRE):
		return _("receptorul nu a putut pregăti înregistrarea")
	return None


def stare(t, procesat, acum=None):
	if getattr(t, "disabled", False):
		return STARE_OPRITA
	if procesat:
		return STARE_TERMINATA
	s = getattr(t, "state", _ASTEAPTA)
	if s in (_ASTEAPTA, _PREGATIT):
		acum = time.time() if acum is None else acum
		try:
			trecut = int(t.begin) + PRAG_NU_POATE < acum
		except (AttributeError, TypeError, ValueError):
			trecut = False
		if trecut and cauzaNuPoate(t):
			return STARE_NU_POATE
	if s == _PREGATIT:
		return STARE_INCEPE
	if s == _RULEAZA:
		return STARE_COMUTAT if getattr(t, "justplay", False) else STARE_INREGISTREAZA
	if s == _TERMINAT:
		return STARE_TERMINATA
	return STARE_ASTEAPTA


def textStare(t, procesat, acum=None):
	return _(TEXTE_STARE[stare(t, procesat, acum)])


def ruleaza(t):
	try:
		return bool(t.isRunning())
	except Exception:
		return getattr(t, "state", _ASTEAPTA) in (_PREGATIT, _RULEAZA)


# ------------------------------------------------------------------ texts

def ziText(ts):
	lt = time.localtime(int(ts))
	return "%s, %d.%02d.%d" % (_(ZILE[lt.tm_wday]), lt.tm_mday, lt.tm_mon, lt.tm_year)


def oraText(ts):
	lt = time.localtime(int(ts))
	return "%02d:%02d" % (lt.tm_hour, lt.tm_min)


def zileRepetare(repeated):
	"""Days of a repeating timer (bit 0 = Monday ... bit 6 = Sunday)."""
	repeated = int(repeated or 0)
	if repeated & 127 == 127:
		return _("în fiecare zi")
	if repeated & 127 == 31:
		return _("de luni până vineri")
	return ", ".join(_(ZILE[z]) for z in range(7) if repeated & (1 << z))


def faraSfarsit(t):
	return bool(getattr(t, "justplay", False)) and int(t.end) - int(t.begin) < PRAG_FARA_SFARSIT


def minute(t):
	return max(0, (int(t.end) - int(t.begin)) // 60)


def numeCanal(t):
	try:
		nume = t.service_ref.getServiceName() or ""
	except Exception:
		nume = ""
	# DVB highlight signs (0x86, 0x87) from names coming from the broadcaster are not shown
	return nume.replace(u"\u0086", u"").replace(u"\u0087", u"")


def textCand(t):
	"""When it starts: day and times, or repetition days and times."""
	if faraSfarsit(t):
		ore = _("la %s") % oraText(t.begin)
	else:
		ore = _("%s-%s (%d min)") % (oraText(t.begin), oraText(t.end), minute(t))
	if getattr(t, "repeated", 0):
		return _("Se repetă: %s, %s") % (zileRepetare(t.repeated), ore)
	return "%s, %s" % (ziText(t.begin), ore)


def textDupa(t):
	return _(TEXTE_DUPA.get(getattr(t, "afterEvent", DUPA_AUTOMAT), TEXTE_DUPA[DUPA_AUTOMAT]))


def locInregistrare(t=None, implicit=None):
	"""Folder where the recording goes: the timer's, otherwise the default location (config.usage.default_path)."""
	d = getattr(t, "dirname", None) if t is not None else None
	if d:
		return d
	if implicit is not None:
		return implicit
	try:
		from Components.config import config
		return config.usage.default_path.value
	except Exception:
		return "/hdd/movie/"


def locNou():
	"""Path for a new recording set from the screen (preferredTimerPath, like TimerEditList.addCurrentTimer)."""
	try:
		from Components.UsageConfig import preferredTimerPath
		loc = preferredTimerPath()
	except Exception:
		loc = None
	return loc or locInregistrare()


def oreImplicite(acum=None):
	"""(start, end) for a new recording without a guide show: after INCEPE_PESTE_S, at the exact minute, and
	DURATA_IMPLICITA_S. Same on the TV (TimerEditList) and the web page."""
	acum = int(time.time() if acum is None else acum)
	inceput = (acum + INCEPE_PESTE_S + 59) // 60 * 60
	return inceput, inceput + DURATA_IMPLICITA_S


def _decodare():
	"""Components/HdsDecodare ("Decode later" recordings), or None when missing."""
	try:
		from Components import HdsDecodare
		return HdsDecodare
	except ImportError:
		return None


def textCe(t):
	"""Action: toggle or record (where and what the receiver does after); for a "Decode later" one (only with the
	receiver's decoding program) and its sign."""
	if getattr(t, "justplay", False):
		return _("Doar schimbă canalul, nu înregistrează.")
	text = _("Înregistrează în %s. După înregistrare: %s.") % (locInregistrare(t), textDupa(t))
	D = _decodare()
	if D is not None and D.seAplica(t):
		text += " %s." % _(D.TXT_SEMN)
	return text


def textStareRand(t, procesat, acum=None):
	""""Status: ..." or, for one that won't start, the cause in plain language."""
	if stare(t, procesat, acum) == STARE_NU_POATE:
		return _("Nu pornește: %s. Încerc din nou.") % cauzaNuPoate(t)
	return _("Stare: %s.") % textStare(t, procesat, acum)


def descriereScurta(t, loc_ocupat=0):
	"""Show description on one line, truncated with "..." so that, together with `loc_ocupat` characters, it fits in
	MAX_RAND_STARE."""
	descriere = (getattr(t, "description", "") or "").strip().replace("\n", " ")
	maxim = max(MIN_DESCRIERE, min(MAX_DESCRIERE, MAX_RAND_STARE - loc_ocupat - 1))
	if len(descriere) > maxim:
		descriere = descriere[:maxim - 1].rstrip() + u"…"
	return descriere


def randuriDetalii(t, procesat, acum=None):
	"""Detail parts: {when, what, status, description, nu_poate}; the screen displays them on three lines, the web page uses
	them separately (the status is the sign next to the name)."""
	stare_rand = textStareRand(t, procesat, acum)
	nu_poate = stare(t, procesat, acum) == STARE_NU_POATE
	return {
		"cand": textCand(t),
		"ce": textCe(t),
		"stare": stare_rand,
		"descriere": descriereScurta(t, len(stare_rand)),
		"nu_poate": stare_rand if nu_poate else "",
	}


def detalii(t, procesat, acum=None):
	"""Lines under the list for the selected timer: when, what it does, the status (and the shortened event description)."""
	d = randuriDetalii(t, procesat, acum)
	randuri = [d["cand"], d["ce"]]
	randuri.append(("%s %s" % (d["stare"], d["descriere"])) if d["descriere"] else d["stare"])
	return "\n".join(randuri)


# ------------------------------------------------------------------ location and free space

def marimeText(octeti):
	"""12,3 GB / 850 MB (virgula zecimala)."""
	if octeti is None:
		return ""
	gb = octeti / float(1024 ** 3)
	if gb >= 1:
		return ("%.1f GB" % gb).replace(".", ",")
	return "%d MB" % (octeti // (1024 ** 2))


def citesteLoc(cale, verifica=None, statvfs=None, text_motiv=None):
	"""The actual reading (touches the disk, so only on one thread): {path, good, reason, free, total, text, detail}. `text`
	is the simple phrase, `detaliu` the explanation (free space or technical cause)."""
	if verifica is None or text_motiv is None:
		from Components import HdsStocare
		verifica = verifica or HdsStocare.verificaDisc
		text_motiv = text_motiv or HdsStocare.textMotiv
	statvfs = statvfs or getattr(os, "statvfs", None)
	bun, motiv = verifica(cale)
	rez = {"cale": cale, "bun": bool(bun), "motiv": motiv, "liber": None, "total": None}
	if bun:
		try:
			s = statvfs(cale)
			rez["liber"] = int(s.f_bavail) * int(s.f_frsize)
			rez["total"] = int(s.f_blocks) * int(s.f_frsize)
		except Exception:
			pass
		rez["text"] = _("Înregistrările se salvează în %s.") % cale
		if rez["liber"] is not None:
			rez["detaliu"] = _("Liber: %s din %s.") % (marimeText(rez["liber"]), marimeText(rez["total"]))
		else:
			rez["detaliu"] = ""
	else:
		rez["text"] = _("Nu am unde să înregistrez. Conectează un stick USB sau un hard disk.")
		detaliu = text_motiv(motiv, cale)
		rez["detaliu"] = (detaliu[:1].upper() + detaliu[1:] + ".") if detaliu else ""
	return rez


_zavor = threading.Lock()
_citiri = {}        # path -> last result (with "time")
_in_lucru = set()   # paths that have a reading thread running


def _citesteSiTine(cale, citeste):
	try:
		rez = citeste(cale)
	except Exception as eroare:
		print("[HdsInregistrariProgramate] citirea locului %s: %s" % (cale, eroare))
		rez = {"cale": cale, "bun": False, "motiv": "eroare", "liber": None, "total": None,
			"text": _("Nu am putut citi locul înregistrărilor."), "detaliu": str(eroare)[:120]}
	rez["timp"] = time.time()
	with _zavor:
		_citiri[cale] = rez
		_in_lucru.discard(cale)


def _pornesteFir(cale, citeste):
	fir = threading.Thread(target=_citesteSiTine, args=(cale, citeste))
	fir.daemon = True
	fir.start()


def cereLoc(cale, din_nou=False, acum=None, citeste=None, porneste=None):
	"""Last reading of location `cale` (dictionary of citesteLoc with "time", or None if not yet read) and, if older
	than VARSTA_MAXIMA_LOC (or din_nou), starts a new reading on a thread. Does not touch the disk on the thread that
	calls it. `citeste` and `porneste` are for tests (reading and starting the thread)."""
	acum = time.time() if acum is None else acum
	with _zavor:
		rez = _citiri.get(cale)
		vechi = rez is None or din_nou or acum - rez.get("timp", 0) >= VARSTA_MAXIMA_LOC
		pornesc = vechi and cale not in _in_lucru
		if pornesc:
			_in_lucru.add(cale)
	if pornesc:
		try:
			(porneste or _pornesteFir)(cale, citeste or citesteLoc)
		except Exception as eroare:
			print("[HdsInregistrariProgramate] firul de citire nu a pornit: %s" % eroare)
			with _zavor:
				_in_lucru.discard(cale)
	return dict(rez) if rez is not None else None


def seCiteste(cale):
	with _zavor:
		return cale in _in_lucru


def uitaCitirile():
	"""For tests."""
	with _zavor:
		_citiri.clear()
		_in_lucru.clear()


# ------------------------------------------------------------------ location of new recordings (list and web)

def _lotStocare(L=None):
	"""Components/HdsLocInregistrari.py (connected disks and their selection) or None if missing from the image."""
	if L is not None:
		return L
	try:
		from Components import HdsLocInregistrari
		return HdsLocInregistrari
	except ImportError:
		return None


_scrise = set()


def _oDataInJurnal(text):
	"""An error that would repeat on every read (screen asks at 250 ms, page at 30 s) is written only
	once."""
	if text not in _scrise:
		_scrise.add(text)
		print("[HdsInregistrariProgramate] %s" % text)


def _necitit(cale):
	return {"citit": False, "bun": None, "cale": cale, "text": _("Se citește locul înregistrărilor..."),
		"detaliu": "", "alege": False, "liber": None, "total": None, "se_citeste": True}


def stareLocNou(din_nou=False, L=None, cale=None):
	"""Where new recordings go, for the TV list and web page: {read, good, path, text, detail, choose, free, total,
	se_citeste}. `alege` says the "Recording location" screen has something to offer (a good disk that is not chosen, or the
	location is not good). On thread enigma2 only /proc/mounts and the disk manager are read; free space
	and disk checks run on the thread (HdsLocInregistrari.cereStare)."""
	cale = cale or locNou()
	L = _lotStocare(L)
	if L is None:
		rez = cereLoc(cale, din_nou=din_nou)
		if rez is None:
			return _necitit(cale)
		return {"citit": True, "bun": bool(rez.get("bun")), "cale": cale, "text": rez.get("text", ""),
			"detaliu": rez.get("detaliu", ""), "alege": False, "liber": rez.get("liber"), "total": rez.get("total"),
			"se_citeste": seCiteste(cale)}
	cand, necit = [], []
	try:
		cand = L.candidati()
	except Exception as eroare:
		_oDataInJurnal("discurile montate: %s" % eroare)
	try:
		necit = L.necitite()
	except Exception as eroare:
		_oDataInJurnal("discurile necitite: %s" % eroare)
	stare_disc, se_citeste = L.cereStare(cand, cale, din_nou)
	if stare_disc is None:
		return _necitit(cale)
	t = L.texte(stare_disc, cand, necit, L.SCOP_MENIU, cale, None, se_citeste)
	loc = stare_disc.get("loc") or {}
	folosire = [r for r in t.get("randuri", []) if r.get("actiune") == L.ACT_FOLOSESTE]
	# multiple good disks, none remembered: not a problem (receiver asks once, at the first recording)
	intrebare = bool(t.get("intrebare"))
	rez = {"citit": True, "bun": bool(t.get("bun")) or intrebare, "cale": cale, "liber": loc.get("liber"),
		"total": loc.get("total"), "alege": bool(folosire) or not t.get("bun"), "se_citeste": bool(se_citeste),
		"automat": t.get("automat"), "intrebare": intrebare}
	if t.get("automat") and t.get("bun"):
		# location not ready yet, but the disk chooses itself at the first recording (HdsLocInregistrari.decizie), perhaps
		# different from the one in the path: same phrases as the "Recording location" screen (disk name and free space)
		rez["text"] = t.get("text", "")
		rez["detaliu"] = t.get("detaliu_loc", t.get("detaliu", ""))
	elif intrebare:
		rez["text"] = _("Am găsit mai multe discuri. La prima înregistrare te întreb pe care salvez.")
		rez["detaliu"] = t.get("detaliu_loc", "")
	elif rez["bun"]:
		folosit = [d for d in stare_disc.get("discuri") or [] if d.get("folosit")]
		if folosit:
			rez["text"] = _("Înregistrările noi se salvează pe „%s”.") % folosit[0].get("nume", "")
		else:
			rez["text"] = _("Înregistrările noi se salvează în %s.") % cale
		parti = []
		if loc.get("liber") is not None:
			parti.append(_("Liber: %s din %s.") % (marimeText(loc["liber"]), marimeText(loc["total"])))
		if folosit:
			parti.append(_("Dosarul: %s.") % cale)
		rez["detaliu"] = " ".join(parti)
	else:
		rez["text"] = t.get("text", "")
		# under the TV list there is a single line (with "OK opens menu..." after it): what to do; full explanations
		# (advice on internal memory, bad or unread disks) are in the "Recording location" screen and on the
		# /storage page
		rez["detaliu"] = t.get("detaliu", "") if t.get("cauta") else _("Conectează un stick USB sau un hard disk extern.")
	return rez


def textLocProgramare(L=None):
	"""After a scheduled recording from the web (ghid_web, temporizatoare_web): where it will be saved, briefly, from the
	last disk reading (stareLocNou); "" while there is no reading. Without any good disk: what to do until the
	recording time (the person programming from the phone does not see the TV)."""
	try:
		rez = stareLocNou(L=L)
	except Exception as eroare:
		_oDataInJurnal("locul pentru raspunsul programarii: %s" % eroare)
		return ""
	if not rez.get("citit"):
		return ""
	if rez.get("bun"):
		return rez.get("text", "")
	return " ".join(x for x in (rez.get("text", ""), _("Conectează un stick USB sau un hard disk extern."),
		_("Conectează-l înainte de ora înregistrării.")) if x)


# ------------------------------------------------------------------ recording log

_NUMAR = re.compile(r"-?\d+")


def _numar(mesaj):
	m = _NUMAR.search(mesaj or "")
	return int(m.group(0)) if m else 0


# iRecordableService events (lib/service/iservice.h): evStart, evEnd, evTunedIn, evTuneFailed, evRecordRunning,
# evRecordStopped, evNewProgramInfo, evRecordFailed, evRecordWriteError, evNewEventInfo
_EVENIMENTE = {
	0: N_("Scrierea pe disc a început."),
	1: N_("Scrierea pe disc s-a terminat."),
	3: N_("Canalul nu a putut fi recepționat."),
	7: N_("Înregistrarea a căzut."),
	8: N_("Nu se mai poate scrie pe disc. Poate e plin."),
}


def textJurnal(cod, mesaj):
	"""A line from the timer log (RecordTimerEntry.log, in English) in plain language. The original message remains next
	to it, smaller, for those looking for the technical cause."""
	mesaj = str(mesaj or "")
	try:
		cod = int(cod)
	except (TypeError, ValueError):
		return mesaj
	if cod == 0:
		return _("S-a ales numele fișierului.")
	if cod == 1:
		return _("Niciun tuner nu poate recepționa canalul acum.")
	if cod == 2:
		return _("Pregătirea înregistrării nu a mers.")
	if cod == 4:
		return _("Nu am putut scrie pe disc datele înregistrării.")
	if cod == 5:
		pas = _numar(mesaj)
		if pas == _PREGATIT:
			return _("Se pregătește.")
		if pas == _RULEAZA:
			return _("Pornește.")
		if pas == _TERMINAT:
			return _("Se termină.")
		return mesaj
	if cod == 6:
		return _("Pregătită; așteaptă ora de început.")
	if cod == 7:
		return _("Nu s-a putut pregăti.")
	if cod == 8:
		if mesaj.startswith("asking"):
			return _("Te întreb dacă pot schimba canalul.")
		return _("Nu e nevoie să schimb canalul privit.")
	if cod == 9:
		return _("Schimb canalul fără să întreb.")
	if cod == 10:
		return _("Încerc din nou peste %d secunde.") % _numar(mesaj)
	if cod == 11:
		if mesaj.startswith("wakeup"):
			return _("Receptorul pornește și trece pe canal.")
		if mesaj.startswith("start"):
			return _("Pornește înregistrarea.")
		return _("Trec pe canal.")
	if cod == 12:
		if mesaj.startswith("autoinc"):
			return _("Înregistrarea se prelungește cu %d minute.") % _numar(mesaj)
		return _("Înregistrarea s-a oprit.")
	if cod == 13:
		if mesaj.startswith("start record"):
			return _("Înregistrarea nu a pornit (eroarea %d).") % _numar(mesaj)
		return _("Am trecut pe canalul înregistrării.")
	if cod == 14:
		return _("Canalul nu s-a schimbat, deci înregistrarea probabil nu merge.")
	if cod == 15:
		return _("Ora înregistrării s-a schimbat.")
	if cod == 16:
		ev = _numar(mesaj)
		if ev in _EVENIMENTE:
			return _(_EVENIMENTE[ev])
		return _("Mesaj tehnic al înregistrării.")
	if cod == COD_FARA_DISC:
		loc = mesaj.split(" in ", 1)[1].rsplit(" (", 1)[0] if " in " in mesaj else ""
		return _("Nu am unde să înregistrez: %s nu este pe un stick sau pe un hard disk.") % loc
	if cod == COD_DECODARE:
		if mesaj.startswith("recording kept"):
			return _("Se înregistrează criptată, pentru decodarea de mai târziu.")
		return _("Canalul nu poate fi înregistrat criptat; se decriptează acum.")
	return mesaj


def oraJurnal(ts):
	"""Time of a log line: DD.MM.YYYY HH:MM."""
	lt = time.localtime(int(ts))
	return "%02d.%02d.%d %02d:%02d" % (lt.tm_mday, lt.tm_mon, lt.tm_year, lt.tm_hour, lt.tm_min)


def jurnal(t):
	"""[{moment, time, text, original}] in log order (oldest first)."""
	rez = []
	for intrare in list(getattr(t, "log_entries", None) or []):
		try:
			moment, cod, mesaj = int(intrare[0]), intrare[1], str(intrare[2])
		except (IndexError, TypeError, ValueError):
			continue
		rez.append({"moment": moment, "ora": oraJurnal(moment), "text": textJurnal(cod, mesaj), "original": mesaj})
	return rez


# ------------------------------------------------------------------ a repeated recording currently running

def alegeriRepetata():
	"""[(text, choice)] for Yellow on a running repeated recording (TV and web)."""
	return [
		(_("Oprește acum, dar pornește data viitoare"), ALEGERE_ACUM),
		(_("Oprește acum și nu mai porni"), ALEGERE_TOT),
		(_("Lasă-o acum, dar nu mai porni data viitoare"), ALEGERE_VIITOR),
	]


def intrebareRepetata(t):
	if getattr(t, "justplay", False):
		return _("Schimbarea repetată a canalului merge acum. Ce faci?")
	return _("Înregistrarea repetată merge acum. Ce faci?")


def opresteRepetata(rt, t, alegere):
	"""One of ALEGERI_REPETATA on a repeated recording that is running; save. False for an unknown choice."""
	if alegere not in ALEGERI_REPETATA:
		return False
	if alegere in (ALEGERE_ACUM, ALEGERE_TOT):
		t.enable()
		t.processRepeated(findRunningEvent=False)
		rt.doActivate(t)
	if alegere in (ALEGERE_VIITOR, ALEGERE_TOT):
		t.disable()
	rt.timeChanged(t)
	rt.saveTimer()
	return True


def existaInca(rt, t):
	"""The timer is still in RecordTimer (not removed by someone else: web page, guide, second bar)."""
	return t is not None and (t in rt.timer_list or t in rt.processed_timers)


def cautaEmisiune(rt, service, event):
	"""Scheduling the event from the guide, including one that arrived in the meantime from the phone."""
	if event is None or service is None:
		return None
	ref = service.ref.toString()
	referinte = [ref]
	for n in range(event.getNumOfLinkageServices()):
		referinte.append(event.getLinkageService(service.ref, n).toString())
	eid = event.getEventId()
	for t in rt.timer_list:
		if eid is not None and eid >= 0 and t.eit == eid and t.service_ref.ref.toString() in referinte:
			return t
	# A manual schedule might not have the event ID. Same recognition as in the web guide.
	from Components import HdsTemporizare
	for ref in referinte:
		t = HdsTemporizare.cauta(ref, {"id": eid, "begin": event.getBeginTime(), "dur": event.getDuration()}, rt)
		if t is not None:
			return t
	return None


# ------------------------------------------------------------------ window fields (web)

CAMPURI = ("name", "description", "justplay", "begin", "end", "repeated", "repeatedbegindate", "afterEvent", "dirname",
	"service_ref", "hdsDecodareMaiTarziu")


def instantaneu(t):
	return dict((c, getattr(t, c, None)) for c in CAMPURI)


def reface(t, inainte):
	for c, v in inainte.items():
		setattr(t, c, v)


def aplicaCampuri(t, campuri):
	"""Sets the timer fields ({name, description, justplay, begin, end, repeated, repeatedbegindate,
	afterEvent, dirname, service_ref, hdsDecodareMaiTarziu}); missing field = unchanged."""
	for c in CAMPURI:
		if c in campuri:
			setattr(t, c, campuri[c])


def modifica(rt, t, campuri, verificare):
	"""Like Green in a recording window (TimerEditList.finishedEdit): new fields, overlap check (check =
	TimerSanityCheck), then timeChanged + saveTimer. On overlap, everything reverts. ->
	(True, None) or (False, overlapped list)."""
	inainte = instantaneu(t)
	aplicaCampuri(t, campuri)
	v = verificare(rt.timer_list, t)
	if not v.check():
		suprapuse = v.getSimulTimerList()
		reface(t, inainte)
		return False, suprapuse
	rt.timeChanged(t)
	rt.saveTimer()
	return True, None


# ------------------------------------------------------------------ channels that cannot be recorded yet

# Shared by instant recording, timer entry and the web interface.
T_CANAL_NEINREGISTRABIL = N_("Acest canal nu poate fi înregistrat.")
T_LIMITA_FLUX = {
	"dab": N_("Înregistrarea posturilor DAB+ din satelit nu e încă posibilă."),
	# 0.7.4: type 1 channels with a server address (IPTV saved as type 1, another receiver's stream on 8001) are viewed via lib/service/hdsfluxhttp.cpp,
	# but their recording is not implemented; the message does not show the reference (the path contains the provider's
	# username and password)
	"retea": N_("Înregistrarea canalelor care vin prin rețea (IPTV de tip 1, fluxul altui receptor) nu e încă posibilă."),
}
T_DETALIU_TEHNIC = N_("Detaliu tehnic: %s")


def _refText(ref, metode=("toString", "getPath")):
	"""Reference as text: from text, from eServiceReference (toString, getPath) or from ServiceReference (.ref)."""
	if ref is None:
		return ""
	if isinstance(ref, str):
		return ref
	r = getattr(ref, "ref", ref)
	parti = []
	for metoda in metode:
		f = getattr(r, metoda, None)
		if f is None:
			continue
		try:
			v = f()
		except Exception:
			continue
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		if v:
			parti.append(v)
	return " ".join(parti)


def felNeinregistrabil(ref):
	"""Return a reason only for unsupported recording sources."""
	text = _refText(ref)
	if not text:
		return None
	try:
		from Components import HdsCapLista
	except ImportError:
		return None
	fields = text.split(":", 10)
	if len(fields) == 11 and fields[0] == "1" and HdsCapLista.caleInregistrareT2(fields[10]):
		return None
	fel = HdsCapLista.fel_flux(text)
	if fel in T_LIMITA_FLUX:
		return fel
	if fel in (None, "t2") and _canalPrinRetea(text):
		return "retea"
	return None


def _canalPrinRetea(text):
	"""A 1-type reference with the http:// address of a server (not the image relays, caught before fel_flux)."""
	mic = text.lower()
	return mic.startswith("1:") and ("http%3a//" in mic or "http://" in mic)


def textLimitaInregistrare(ref, tr=_):
	"""Translate the recording restriction if one applies."""
	fel = felNeinregistrabil(ref)
	return tr(T_LIMITA_FLUX[fel]) if fel else None


def mesajNeinregistrabil(ref, tr=_):
	"""Do not expose HTTP addresses even on a failed recording attempt."""
	mesaj = tr(T_CANAL_NEINREGISTRABIL)
	limita = textLimitaInregistrare(ref, tr)
	if limita:
		return mesaj + "\n\n" + limita
	text = _refText(ref, ("toString",)) or _refText(ref)
	if text and not _canalPrinRetea(text):
		return mesaj + "\n\n" + tr(T_DETALIU_TEHNIC) % text
	return mesaj
