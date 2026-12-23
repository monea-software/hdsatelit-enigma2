# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsOcrLimbaGhicita.py: language of a DVB subtitle without declared language, guessed by channel, so that text recognition
# (Components/HdsOcrSubtitrari.py) can read pictures with that language's model.
#
# WHY: a DVB track without language (und, qaa, empty) was read with the Romanian model. On pages in other Latin languages, the
# Romanian model makes 5,6 % errors in letters and writes diacritics incorrectly, while the true language model 0,16 % (measured
# on real pages). The general Latin alphabet model would have helped, but it takes ~270 MB of memory; therefore: without it,
# language guessed by channel.
#
# SOURCE ORDER (the first one that gives a language wins):
#   1. SURSA_GHID: TV guide (EIT, current program) has DVB subtitle components (stream_content 3, type 0x10-0x2F) with written
#      language; only when all those with known language say the same language (from Python the component cannot be linked
#      to the track PID, so two different languages say nothing);
#   2. SURSA_SUNET: channel audio tracks, in PMT order: first with known language (a dual "ces/slk" track gives the
#      first language); an audio description track only when there is no other (it has the channel language anyway);
#   3. SURSA_GHID_SUNET: audio components from the TV guide (stream_content 2, 4, 6, 7), same rule, when PMT does not
#      state the audio language;
#   4. SURSA_TRANSPONDER: language of other channels on the same transponder (base of channels on the receiver), one vote
#      per channel (first audio language, otherwise first declared DVB subtitle); only with at least MIN_VOTURI votes and
#      at least PROPORTIE_VOTURI of them for the same language. Channel packages are made by country, so the
#      transponder tells the channel's country better than the provider in lamedb ("M7", "SES": no language).
#   Nothing: (None, None). Subtitle remains the station's image (Components/HdsOcrSubtitrari.IMPLICIT_FARA_LIMBA).
#
# Languages are canonical ISO 639-2/T codes (ron, deu, fra, ces, spa ...), as given by
# Components/HdsPisteLimbi.limbiDinText; the OCR model code is then chosen by HdsOcrSubtitrari (LIMBA_MODEL, VARIANTS).
#
# The module imports nothing from enigma2 on load: PC tests provide the data (tests/test_ocr_limba_ghicita.py).
# Reading the current channel (dateCanalDeAcum) is at the end, with late imports; memory only, no disk and demux.

from __future__ import absolute_import

SURSA_GHID = "ghid"
SURSA_SUNET = "sunet"
SURSA_GHID_SUNET = "ghid_sunet"
SURSA_TRANSPONDER = "transponder"
SURSE = (SURSA_GHID, SURSA_SUNET, SURSA_GHID_SUNET, SURSA_TRANSPONDER)

# component_descriptor (EN 300 468, table 26): stream_content 3 = subtitles; types 0x10-0x1F DVB subtitles, 0x20-0x2F DVB
# subtitles for the hearing impaired (teletext uses 0x01-0x03 and is not an image)
CONTINUT_SUBTITRARE = 0x03
TIPURI_SUBTITRARE_DVB = frozenset(range(0x10, 0x30))
# audio stream_content: MPEG-1 Layer 2, AC-3, HE-AAC, DTS
CONTINUT_SUNET = frozenset((0x02, 0x04, 0x06, 0x07))

MIN_VOTURI = 3
PROPORTIE_VOTURI = 2.0 / 3.0
MAX_CANALE_TRANSPONDER = 80     # number of transponder channels read from the database (a transponder has 5-30)


def _jurnal(text):
	print("[HdsOcrLimbaGhicita] %s" % text)


def _text(valoare):
	if valoare is None:
		return u""
	if isinstance(valoare, bytes):
		return valoare.decode("utf-8", "replace")
	return u"%s" % (valoare,)


def _modulLimbi():
	try:
		from Components import HdsPisteLimbi as L
		return L
	except Exception:
		try:
			import HdsPisteLimbi as L
			return L
		except Exception:
			return None


def limbi(text):
	"""Text of a language ("deu", "ger", "ces/slk", "Deutsch", "und", "qaa") -> list of canonical codes, [] when unknown
	(Components/HdsPisteLimbi.limbiDinText)."""
	L = _modulLimbi()
	if L is not None:
		try:
			return list(L.limbiDinText(_text(text)))
		except Exception:
			pass
	t = _text(text).strip().lower()
	t = t.split("/")[0].strip()
	if len(t) == 3 and t.isalpha() and not (t[0] == "q" and "a" <= t[1] <= "t") and t not in ("und", "mul", "mis",
			"zxx", "unk", "xxx"):
		return [t]
	return []


def _prima(text):
	l = limbi(text)
	return l[0] if l else None


def dinComponenteSubtitrare(componente):
	"""EIT components (tag, type, stream_content, iso639, text) -> DVB subtitle language, only when all those with a
	known language agree; otherwise None."""
	gasite = []
	for c in componente or ():
		try:
			tip, continut, iso = int(c[1]), int(c[2]), c[3]
		except (TypeError, ValueError, IndexError):
			continue
		if continut != CONTINUT_SUBTITRARE or tip not in TIPURI_SUBTITRARE_DVB:
			continue
		l = _prima(iso)
		if l and l not in gasite:
			gasite.append(l)
	return gasite[0] if len(gasite) == 1 else None


def _descriereAudio(text):
	L = _modulLimbi()
	if L is not None:
		try:
			return bool(L.esteDescriereAudio(_text(text)))
		except Exception:
			pass
	return False


def dinSunet(audio):
	"""Channel audio tracks, in PMT order, as in HdsPisteCanale.din_serviciu (["deu", "MPEG", 0], ...) or as text
	("deu", ...) -> first known language; audio description (third field 1) only if no other exists."""
	rezerva = None
	for p in audio or ():
		if isinstance(p, (list, tuple)):
			text = p[0] if p else u""
			descriere = len(p) > 2 and bool(p[2])
		else:
			text, descriere = p, False
		l = _prima(text)
		if not l:
			continue
		if descriere:
			rezerva = rezerva or l
			continue
		return l
	return rezerva


def dinComponenteSunet(componente):
	"""Audio components from EIT -> first known language (audio description, by its text, only if no other exists)."""
	rezerva = None
	for c in componente or ():
		try:
			continut, iso = int(c[2]), c[3]
		except (TypeError, ValueError, IndexError):
			continue
		if continut not in CONTINUT_SUNET:
			continue
		l = _prima(iso)
		if not l:
			continue
		if _descriereAudio(c[4] if len(c) > 4 else u""):
			rezerva = rezerva or l
			continue
		return l
	return rezerva


def votCanal(rec):
	"""Recording of another channel on the transponder ({"a": [[language, type, description, ...]], "d": [[language, ...]]})
	-> its language (first audio language, otherwise first declared DVB subtitle), or None."""
	if not isinstance(rec, dict):
		return None
	l = dinSunet(rec.get("a"))
	if l:
		return l
	for p in rec.get("d") or ():
		if isinstance(p, (list, tuple)) and p:
			l = _prima(p[0])
			if l:
				return l
	return None


def dinTransponder(canale, min_voturi=MIN_VOTURI, proportie=PROPORTIE_VOTURI):
	"""Recordings of other channels on the transponder -> language of the most, only with at least `min_voturi` votes
	and at least `proportie` of them for the same language; otherwise None."""
	voturi = {}
	ordine = []
	n = 0
	for rec in canale or ():
		l = votCanal(rec)
		if not l:
			continue
		n += 1
		if l not in voturi:
			voturi[l] = 0
			ordine.append(l)
		voturi[l] += 1
	if n < min_voturi:
		return None
	cea = max(ordine, key=lambda l: (voturi[l], -ordine.index(l)))
	return cea if voturi[cea] >= proportie * n else None


def ghiceste(componente=None, audio=None, transponder=None):
	"""Guessed language of a DVB subtitle without a language -> (canonical code, source) or (None,
	None). components: EIT components of the current broadcast; audio: channel audio tracks (PMT order); transponder:
	recordings of other channels on the transponder, or a parameterless function that provides them (called
	only when the first sources yield nothing)."""
	l = dinComponenteSubtitrare(componente)
	if l:
		return l, SURSA_GHID
	l = dinSunet(audio)
	if l:
		return l, SURSA_SUNET
	l = dinComponenteSunet(componente)
	if l:
		return l, SURSA_GHID_SUNET
	if transponder is not None:
		try:
			canale = transponder() if callable(transponder) else transponder
		except Exception as e:
			_jurnal("transponderul: %s" % e)
			canale = None
		l = dinTransponder(canale)
		if l:
			return l, SURSA_TRANSPONDER
	return None, None


# ------------------------------------------------------------------ current channel, on receiver (late imports)

def _cheieTp(k):
	"""Channel key "sid:ns:tsid:onid" -> "ns:tsid:onid" (hex, no leading zeros), or None."""
	if not isinstance(k, str) or k.count(":") != 3:
		return None
	try:
		p = [int(x, 16) for x in k.split(":")]
	except ValueError:
		return None
	return "%x:%x:%x" % tuple(p[1:])


def canaleDePeTransponder(cheie, b=None, maxim=MAX_CANALE_TRANSPONDER):
	"""Recordings ("a", "d") of other channels on the transponder of channel `cheie`, from the already loaded channel
	database (Components/HdsBazaCanale.baza_existenta: without database in memory nothing is read from disk)."""
	tp = _cheieTp(cheie)
	if tp is None:
		return []
	if b is None:
		try:
			from Components import HdsBazaCanale as B
		except ImportError:
			import HdsBazaCanale as B
		b = B.baza_existenta()
	if b is None:
		return []
	rez = []
	for k in b.chei_cu(("a", "d")):
		if k == cheie or _cheieTp(k) != tp:
			continue
		rec = b.cauta(k)
		if rec:
			rez.append({"a": rec.get("a") or [], "d": rec.get("d") or []})
			if len(rez) >= maxim:
				break
	return rez


def dateCanalDeAcum():
	"""On receiver: {"ref", "components", "audio", "transponder"} for the running channel (memory only: kernel
	tracks, current broadcast, already loaded channel database). {} when no DVB channel is running."""
	try:
		import NavigationInstance
		from enigma import iServiceInformation
		nav = NavigationInstance.instance
		service = nav.getCurrentService() if nav is not None else None
		if service is None:
			return {}
		ref = nav.getCurrentlyPlayingServiceReference()
		ref = ref.toString() if ref is not None else u""
	except Exception as e:
		_jurnal("canalul de acum: %s" % e)
		return {}
	try:
		from Components import HdsPisteCanale as P
	except Exception as e:
		_jurnal("pistele canalului: %s" % e)
		return {"ref": ref}
	audio = []
	try:
		rec = P.din_serviciu(service, iServiceInformation) or {}
		audio = rec.get("a") or []
	except Exception as e:
		_jurnal("pistele de sunet: %s" % e)
	componente = []
	try:
		info = service.info()
		componente = P.componente_eit(info, iServiceInformation) if info is not None else []
	except Exception as e:
		_jurnal("ghidul TV: %s" % e)
	cheie = None
	try:
		from Components import HdsIndexCanale as X
		cheie = X.cheie_din_ref(ref)
	except Exception:
		cheie = None
	return {"ref": ref, "componente": componente, "audio": audio,
		"transponder": (lambda: canaleDePeTransponder(cheie)) if cheie else None}
