# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTraducereLocala - TEXT subtitle translation on the receiver, without internet ("On receiver" service in
# Components/HdsTraducereSubtitrari.py, SUB0512A, 05.12.2026). The hds-traducator process client (package of the same name,
# linked to CTranslate2 and sentencepiece; enigma2 talks to it only via the unix SOCKET, one JSON line per request): it
# starts it when the socket is missing, and it exits itself after IESIRE_S without requests (a model takes ~130 MB).
#
# WHERE IT IS SHOWN: only on receivers where the measurement shows it keeps up: ARM processor with NEON (or AArch64),
# at least NUCLEE_MINIM cores and MEMORIE_MINIMA_MB memory (measured on 05.12.2026: SF8008 / HiSilicon 3798MV200, 4 x
# Cortex-A53, ~2,2 s on an English line translated into Romanian; ZGEMMA H8.2H Plus, 2 x Cortex-A7 without NEON, 60-200
# s, so it does not appear there). suitable() is read once (/proc/cpuinfo, /proc/meminfo). After model installation,
# a silent test (test()) translates PROBA_RANDURI lines; over PRAG_PROBA_S per line the service says it runs too
# slowly on this receiver and is no longer used (result remembered in config.hds_traducere.local_proba, rebuilt when
# the model or program changes).
#
# LANGUAGES: OPUS-MT models (Helsinki-NLP, CC-BY 4.0) for subtitles in ENGLISH, to the languages in PAIRS, each package separate
# in the feed (hds-traducere-model-en-<limba>), installed on request (Components/HdsLimbaRestaurare: signed feed, on stick
# when it doesn't fit). A track in another language or without a language moves to the next service in the chain ("language" error,
# without pause for this service): OPUS-MT does not find its source language by itself.
#
# TIME: a request has at most MAX_RANDURI lines (lines of a subtitle page), so the chain's usual term
# arrives; translation leaves in time when the kernel gives the page ahead (teletext, OCR).
#
# API: suitable(), PAIRS, perecheInstalata(source, target), ceLipseste(target), textCeLipseste(code), translate(texts,
# source, target, termen_s), test(target), cereModel(target), stareModel(target), pachetModel(target)

from __future__ import absolute_import

import json
import os
import socket
import subprocess
import threading
import time

PROGRAM = "/usr/bin/hds-traducator"
SOCKET = "/tmp/hds-traducator.sock"
IESIRE_S = 300                # process exits itself after this many seconds without requests (frees model memory)
FIRE = 2                      # process threads (measured: 2 threads = 1.7 s median per line on SF8008, 1 thread = 3.0 s)
DOSAR_MODELE = "/usr/share/hds-traducere"
PREFIX_PACHET = "hds-traducere-model-"
# subtitle language -> human language: (model folder, language prefix requested by multi-target models)
PERECHI = {
	("en", "ro"): ("en-ro", ""),
	("en", "fr"): ("en-fr", ""),
	("en", "it"): ("en-it", ""),
	("en", "ar"): ("en-ar", ">>ara<<"),
}
NUCLEE_MINIM = 4
MEMORIE_MINIMA_MB = 700
MAX_RANDURI = 4
PRAG_PROBA_S = 3.0
INTARZIERE_LENTA_MS = 5000    # a page translated at this much after display is "too late" here (~2 s is the known price; reception criteria: 95% <= 5 s)
PROBA_RANDURI = (
	"Good evening, and welcome to the program.",
	"The weather will stay cold for the rest of the week.",
	"I didn't think you would come back so soon.",
)
PORNIRE_S = 8.0               # how long the socket waits after process startup
INCARCARE_S = 8.0             # extra time for the request that starts the process or changes the model: loading it from
                              # flash (SF8008: 4.7-5.6 s with cold memory, 1.7-2.5 s when already in memory)
VERSIUNE_PROBA = "1"          # changed when the probe changes (old results are redone)

# missing request codes (ceLipseste), with their texts (textCeLipseste)
NEPOTRIVIT, PROGRAM_LIPSA, MODEL_LIPSA, LENT, PROBA_IN_LUCRU, TINTA = (
	"receptor_nepotrivit", "receptor_program", "receptor_model", "receptor_lent", "receptor_proba", "receptor_tinta")


def N_(text):
	return text


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


TEXTE = {
	NEPOTRIVIT: N_("Traducerea pe receptor nu merge încă pe acest model; o aducem când măsurăm receptoare mai puternice."),
	PROGRAM_LIPSA: N_("Se instalează traducerea pe receptor (câteva minute); până atunci lucrează celelalte servicii."),
	MODEL_LIPSA: N_("Se instalează modelul de traducere pentru limba ta (~80 MB); până atunci lucrează celelalte servicii."),
	LENT: N_("Pe acest receptor traducerea locală merge prea încet pentru subtitrări; lucrează celelalte servicii."),
	PROBA_IN_LUCRU: N_("Se măsoară o dată cât de repede traduce receptorul (câteva secunde)."),
	TINTA: N_("Traducerea pe receptor are acum subtitrări în engleză traduse în română, franceză, italiană și arabă; pentru limba ta lucrează celelalte servicii."),
}


def _jurnal(text):
	print("[HdsTraducereLocala] %s" % text)


# ------------------------------------------------------------------ can the receiver?

_POTRIVIT = []


def potrivit(cpuinfo="/proc/cpuinfo", meminfo="/proc/meminfo", reciteste=False):
	"""ARM processor with NEON (or AArch64, "asimd"), at least NUCLEE_MINIM cores and MEMORIE_MINIMA_MB; read once"""
	if _POTRIVIT and not reciteste:
		return _POTRIVIT[0]
	rez = False
	try:
		with open(cpuinfo) as f:
			c = f.read()
		nuclee = sum(1 for r in c.splitlines() if r.startswith("processor"))
		trasaturi = set()
		for r in c.splitlines():
			if r.startswith("Features"):
				trasaturi.update(r.split(":", 1)[1].split())
		with open(meminfo) as f:
			m = f.read()
		total_mb = 0
		for r in m.splitlines():
			if r.startswith("MemTotal:"):
				total_mb = int(r.split()[1]) // 1024
		rez = bool(trasaturi & {"neon", "asimd"}) and nuclee >= NUCLEE_MINIM and total_mb >= MEMORIE_MINIMA_MB
	except Exception as e:
		_jurnal("potrivit: %s" % e.__class__.__name__)
	if not reciteste:
		_POTRIVIT[:] = [rez]
	return rez


def cod2(limba):
	"""ISO 639-1 of a track (two or three letters); "" if unknown"""
	try:
		from Components.HdsTraducereSubtitrari import cod2 as c2
		return c2(limba or "")
	except Exception:
		l = (limba or "").strip().lower()[:3]
		return {"eng": "en", "ron": "ro", "rum": "ro", "fra": "fr", "fre": "fr", "ita": "it", "ara": "ar"}.get(l, l[:2] if len(l) == 2 else "")


def pachetModel(tinta):
	p = PERECHI.get(("en", tinta))
	return PREFIX_PACHET + p[0] if p else ""


def dosarModel(pereche, rad="/"):
	return os.path.join(rad, DOSAR_MODELE.lstrip("/"), pereche)


def _modelBun(dosar):
	return all(os.path.isfile(os.path.join(dosar, f)) for f in
		("model.bin", "config.json", "shared_vocabulary.json", "source.spm", "target.spm"))


def perecheInstalata(sursa, tinta, rad="/"):
	"""(model folder, prefix) for subtitle in `sursa` translated to `tinta`, or None (pair without model or model
	not installed)"""
	p = PERECHI.get((cod2(sursa), tinta))
	if not p:
		return None
	d = dosarModel(p[0], rad)
	return (d, p[1]) if _modelBun(d) else None


def stareModel(tinta, rad="/"):
	""""installed", "missing" or "fara_pereche" (user language without local model)"""
	p = PERECHI.get(("en", tinta))
	if not p:
		return "fara_pereche"
	return "instalat" if _modelBun(dosarModel(p[0], rad)) else "lipsa"


# ------------------------------------------------------------------ speed test (once per model)

def _setari():
	try:
		from Components.config import config
		return getattr(config, "hds_traducere", None)
	except Exception:
		return None


def _semnProba(tinta):
	"""sign of what was probed: probe version, program and model (size and date); other = probe again"""
	p = PERECHI.get(("en", tinta))
	semn = [VERSIUNE_PROBA, tinta]
	for cale in (PROGRAM, os.path.join(dosarModel(p[0]), "model.bin") if p else ""):
		try:
			st = os.stat(cale)
			semn.append("%d.%d" % (st.st_size, int(st.st_mtime)))
		except OSError:
			semn.append("-")
	return "/".join(semn)


def rezultatProba(tinta):
	"""seconds per line measured for the current model, or None (not yet measured)"""
	s = _setari()
	el = getattr(s, "local_proba", None) if s is not None else None
	try:
		semn, sec = (el.value or "").rsplit("=", 1)
		return float(sec) if semn == _semnProba(tinta) else None
	except (AttributeError, ValueError):
		return None


def _punerezultat(tinta, sec):
	s = _setari()
	el = getattr(s, "local_proba", None) if s is not None else None
	if el is not None:
		el.value = "%s=%.2f" % (_semnProba(tinta), sec)
		el.save()


_PROBA = {"in_lucru": False}


def proba(tinta, gata=None):
	"""measures once, on a thread, how long a row takes (PROBA_RANDURI, each in its own request, like subtitles); result in settings;
	ready(sec) on the test thread. False if it doesn't start (another test in progress, missing model)."""
	if _PROBA["in_lucru"] or perecheInstalata("en", tinta) is None:
		return False
	_PROBA["in_lucru"] = True

	def lucru():
		sec = None
		try:
			timpi = []
			for r in PROBA_RANDURI:
				t0 = time.time()
				traduce([r], "en", tinta, termen_s=60.0)
				timpi.append(time.time() - t0)
			timpi.sort()
			sec = timpi[len(timpi) // 2]
			_jurnal("proba %s: %.2f s pe rand" % (tinta, sec))
		except Exception as e:
			_jurnal("proba %s: %s" % (tinta, e.__class__.__name__))
			sec = 99.0
		finally:
			_PROBA["in_lucru"] = False
		_punerezultat(tinta, sec)
		if gata is not None:
			gata(sec)

	threading.Thread(target=lucru, name="HdsTraducereLocalaProba").start()
	return True



def remasoara(tinta):
	"""pages often arrive too late in a row (HdsTraducereSubtitrari._sayIfSlow): speed test is redone now, with the
	receiver loaded as in reality. Until the result, other services in the chain work; if it exceeds PRAG_PROBA_S, the
	service is sidelined (SLOW), and what is missing is reported as with any service. Only from the enigma2
	thread (setting is written)."""
	s = _setari()
	el = getattr(s, "local_proba", None) if s is not None else None
	if el is not None:
		el.value = ""
		el.save()
	return proba(tinta)


# ------------------------------------------------------------------ ce lipseste

def ceLipseste(tinta, rad="/", porneste=True):
	"""[] if the service can translate now to `tinta`, otherwise [code]; start=True requests what is missing by
	itself (program and model from feed, speed test), without questions"""
	if not potrivit():
		return [NEPOTRIVIT]
	stare = stareModel(tinta, rad)
	if stare == "fara_pereche":
		return [TINTA]
	program = os.access(os.path.join(rad, PROGRAM.lstrip("/")), os.X_OK)
	if not program or stare == "lipsa":
		if porneste:
			cereModel(tinta)
		return [PROGRAM_LIPSA if not program else MODEL_LIPSA]
	sec = rezultatProba(tinta)
	if sec is None:
		if porneste:
			proba(tinta)
		return [PROBA_IN_LUCRU]
	if sec > PRAG_PROBA_S:
		return [LENT]
	return []


def textCeLipseste(cod):
	t = TEXTE.get(cod)
	return _t(t) if t else u""


def cereModel(tinta):
	"""program and language model `tinta` from the signed feed (HdsLimbaRestaurare.cereTraducereLocala), once
	per boot; True if requested now"""
	pachet = pachetModel(tinta)
	if not pachet:
		return False
	try:
		from Components import HdsLimbaRestaurare
		return HdsLimbaRestaurare.cereTraducereLocala(["hds-traducator", pachet])
	except Exception as e:
		_jurnal("cereModel: %s" % e.__class__.__name__)
		return False


# ------------------------------------------------------------------ request to process

class EroareLocala(Exception):
	"""type: "language" (pair without model), "program" (process doesn't start), "term", "response" """
	def __init__(self, fel, text=u""):
		Exception.__init__(self, text or fel)
		self.fel = fel


def _socketViu():
	return os.path.exists(SOCKET)


def _pornesteProcesul():
	if not os.access(PROGRAM, os.X_OK):
		raise EroareLocala("program")
	try:
		subprocess.Popen([PROGRAM, "--socket", SOCKET, "--idle-exit", str(IESIRE_S), "--fire", str(FIRE)],
			stdin=open(os.devnull, "rb"), stdout=open(os.devnull, "wb"), stderr=open(os.devnull, "wb"),
			close_fds=True)
	except OSError as e:
		raise EroareLocala("program", str(e))
	termen = time.time() + PORNIRE_S
	while time.time() < termen:
		if _socketViu():
			return
		time.sleep(0.05)
	raise EroareLocala("program", "socketul nu a aparut")


_LACAT = threading.Lock()
_MODEL = {"ultimul": None}     # model of the last successful request (process keeps only one loaded)


def _cere(obiect, termen_s):
	"""one JSON line sent, one JSON line received; starts the process if missing or exited in the meantime"""
	date = (json.dumps(obiect, ensure_ascii=False) + "\n").encode("utf-8")
	with _LACAT:
		for incercare in (1, 2):
			# process started now or different model than the last: the term also receives the model loading (otherwise
			# the first subtitle after receiver boot or process exit would fall on the term, with untranslated page)
			extra = INCARCARE_S if obiect.get("model") and obiect.get("model") != _MODEL["ultimul"] else 0.0
			if not _socketViu():
				_pornesteProcesul()
				extra = INCARCARE_S
			s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
			s.settimeout(max(0.5, termen_s + extra))
			try:
				try:
					s.connect(SOCKET)
				except (socket.error, OSError):
					# socket left from a process that just exited: once with startup
					if incercare == 1:
						try:
							os.unlink(SOCKET)
						except OSError:
							pass
						continue
					raise EroareLocala("program", "legatura refuzata")
				s.sendall(date)
				buf = b""
				while b"\n" not in buf:
					b = s.recv(65536)
					if not b:
						break
					buf += b
				if b"\n" not in buf:
					raise EroareLocala("raspuns", "raspuns neterminat")
				r = json.loads(buf.split(b"\n", 1)[0].decode("utf-8"))
				if r.get("ok") and obiect.get("model"):
					_MODEL["ultimul"] = obiect.get("model")
				return r
			except socket.timeout:
				raise EroareLocala("termen")
			except ValueError:
				raise EroareLocala("raspuns", "nu e JSON")
			finally:
				s.close()
	raise EroareLocala("program")


_RO = {u"ş": u"ș", u"Ş": u"Ș", u"ţ": u"ț", u"Ţ": u"Ț"}


def curata(text, tinta):
	"""Romanian with comma below (OPUS-MT models sometimes write cedilla)"""
	if tinta == "ro":
		for a, b in _RO.items():
			text = text.replace(a, b)
	return text


def traduce(texte, sursa, tinta, termen_s=8.0):
	"""translated rows, in order; EroareLocala for any issue (type "language" = pair has no model)"""
	p = perecheInstalata(sursa, tinta)
	if p is None:
		raise EroareLocala("limba")
	texte = list(texte)
	rez = []
	for i in range(0, len(texte), MAX_RANDURI):
		bucata = texte[i:i + MAX_RANDURI]
		r = _cere({"cerere": "traduce", "model": p[0], "prefix": p[1], "randuri": bucata, "fascicul": 1}, termen_s)
		if not r.get("ok"):
			fel = r.get("eroare") or "raspuns"
			raise EroareLocala("limba" if fel == "model_lipsa" else "raspuns", fel)
		t = r.get("traduceri") or []
		if len(t) != len(bucata):
			raise EroareLocala("raspuns", "numar de randuri")
		rez.extend(curata(x, tinta) for x in t)
	return rez
