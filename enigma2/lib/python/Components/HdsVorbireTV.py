# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Service access and display live exclusively on the main loop.
import queue
import re
import sys
import time
from Components import HdsVorbire as V
_t = V._t

_activ = None
_vechi = []
_tap_inchideri = []
_tap_timer = None
_proba = {"text": "", "lucreaza": False, "pana": 0}
_pagini = {}
LIPSA_S = 10		# seconds the missing-key message stays on the TV
MODEL_S = 15		# seconds the "model turned off in your account" message stays on the TV (it carries the exact step)
_model_aratat = set()	# (epoch of the settings, service, model) already told on the TV: once, again after a key or setting change
# A reader that gets no sound right after a zap is tried again: some drivers give nothing to a PES filter opened while
# the decoder starts (ZGEMMA H8.2H Plus), and a slow internet stream may need more than the reader waits (measured:
# 8 s to PLAYING). After the short retries, keep trying at a low rate on the same channel.
PAUZE_REINCERCARE = (2.0, 4.0, 8.0)
PAUZA_RECUPERARE = 60.0
# PRF0112C: the 100 ms step ran on the main loop even with speech off (factory default): config lookups, the bar, the
# subtitle widget hidden again ten times a second. Off, the step runs every PAS_OPRIT_MS; turning speech on (the setting
# notifier) or a key check from the web page wakes it at once, back to PAS_MS.
PAS_MS = 100
PAS_OPRIT_MS = 2000
PLAYERE_EXTERNE = ("5001", "5002")	# gstplayer, exteplayer3 (ServiceApp): other processes, no copy inside enigma2
BRUTE_ASTEAPTA = 8	# recognised long windows kept for the next steps
AVANS_MAX_S = 60.0	# the most a film gives its sound ahead of the picture
SUBTITRARI_S = 3.0	# a film is given this long to show the subtitles it has inside before its speech is sent
LUNGIME_S = 12.0		# a film whose source is known may say its length this late
COTA_S = 12		# seconds the "speech paused: no quota" message stays on the TV (once per pause)
# VRB0712A: the sound guard. While speech reads a DVB channel through a demux filter, the audio clock of the decoder
# (getInfo(sUser + 41), servicedvb.cpp: AUDIO_GET_PTS) is read every PTS_PAS_S. If it stands still PTS_OPRIT_S after it
# moved on this channel while our reader still takes audio frames out of the stream (within PTS_CADRE_S: the stream is
# there, so it is not the signal), the sound is not muted and it belongs to the channel, the reader is closed at once
# and the clock is watched PTS_VERIFICARE_S more: the filter that took the sound leaves it stopped after it closes
# (measured on ZGEMMA H8.2H Plus, until the next zap), so only then the channel is left alone and that kind of filter
# is not used again until enigma2 restarts; a clock that moves again was not our filter (read again later). A -1 or -2
# from the driver starts the count again. A channel whose driver gives no audio clock (AC-3 on the H8) has no guard.
PTS_PAS_S = 1.0
PTS_OPRIT_S = 3.0
PTS_CADRE_S = 1.5
PTS_VERIFICARE_S = 4.0
PTS_LIPSA_CITIRI = 5
INFO_PTS_VIDEO, INFO_PTS_SUNET = 40, 41		# iServiceInformation.sUser + 40 / + 41 (servicedvb.cpp)
# HiSilicon: speech reads the audio PID on a demux other than the decoder's (HdsVorbire, VRB0712A), in this order (demux2
# refuses a PES filter on ZGEMMA H8.2H Plus). That demux may be fed by another tuner: the PES clock of what it reads must
# stay within ALT_FLUX_MAX_S of the audio clock of the decoder, else (3 reads in a row) the reader is closed.
DEMUX_ALTE = (1, 0)
ALT_FLUX_MAX_S = 10.0
JURNAL_CITIRE_S = (60.0, 300.0)	# a line about the reading (filter, bytes, the audio clock) after 60 s, then every 300 s
_filtre_oprite = set()	# filter kinds ("PES", "TS", "PES-alt") that took the sound of the decoder in this enigma2 process
# SUB1812A: the "no sound" message is told only for a reason recorded on the channel being watched (before, a reason left
# from the previous channel was told on the next one: Al Jazeera on ZGEMMA H8.2H Plus, after a scrambled channel, where
# speech was off by hand), MESAJ_SUNET_S after the first failure there (the short retries had their chance; a reason no
# retry can change: MESAJ_SUNET_SIGUR_S), with the reason in its words, and only while the channel itself plays (its audio
# or picture clock moved within REDA_S): a scrambled channel without a key or a lost signal gets no subtitle message (the
# HdsEcranNegru access screen explains it). Scrambled ("criptat") needs a clock seen moving, the HiSilicon drivers give it.
MESAJ_SUNET_S = 15.0
MESAJ_SUNET_SIGUR_S = 6.0
CAUZE_SIGURE = ("criptat", "paza")
REDA_S = 5.0
_putin = set()
_fara_copie = set()		# films whose player gave no copy of the sound (an unknown codec): read from the mix instead
_ceasuri_merg = [False]	# the driver gave a decoder clock in this process: a clock that stays 0 or -1 means nothing plays
_cota_aratata = [0.0]	# until when the quota message is not looked at again


def inchideTapCandGata(worker, reader, info):
	global _tap_timer
	_tap_inchideri.append((worker, reader, info))
	if _tap_timer is None:
		from enigma import eTimer
		_tap_timer = eTimer()
		_tap_timer.callback.append(curataTap)
	_tap_timer.start(100, True)


def curataTap():
	# Keep the old service and its demux lease alive until the PES fd really is closed.
	from enigma import iServiceInformation
	from Components.HdsCopieSunet import elibereaza
	code = getattr(iServiceInformation, "sHdsSpeechStop", None)
	for item in list(_tap_inchideri):
		worker, reader, info = item
		if reader and reader.fir.is_alive():
			continue
		try:
			if code is not None and elibereaza(info, reader):
				info.getInfoObject(code)
		except Exception as e:
			V._jurnal("audio copy release: %s" % e.__class__.__name__)
		finally:
			_tap_inchideri.remove(item)
	if _tap_inchideri:
		_tap_timer.start(100, True)


def textCurent(v):
	if getattr(v, "avans", None) is not None:
		return v.avans.stare or ""
	fraze = getattr(getattr(v, "owner", None), "hdsFraze", None)
	if fraze is not None and fraze.stare:
		return fraze.stare
	if v and getattr(v, "post_activ", False):
		return getattr(v, "text_post", "") if time.monotonic() < getattr(v, "expira_post", 0) else ""
	return v.text if v and time.monotonic() < v.expira else ""


def leagaPagina(generatie, v, elemente=1, originale=()):
	if generatie:
		_pagini[generatie] = (v, v.canal_prioritate, getattr(v, "epoca_nativa", 0), elemente, tuple(originale))
		while len(_pagini) > 256:
			_pagini.pop(next(iter(_pagini)))


def rezultatNativ(generatie, texte):
	leg = _pagini.pop(generatie, None)
	if leg:
		v, canal, epoch = leg[:3]
		if nativa() is v and canal == v.canal_prioritate and epoch == getattr(v, "epoca_nativa", 0):
			originale = leg[4] if len(leg) > 4 else ()
			ecou = any(V._traducere().netradusa(a, b) for a, b in zip(originale, texte))
			if not texte or (originale and len(texte) != len(originale)) or ecou or any(not isinstance(t, str) or not t.strip() for t in texte):
				v.text_post = ""
				v.motiv = "traducere"
				v.nativ_esec = True
				return False
			v.nativ_esec = False
			v.text_post = "\n".join(t for t in texte if t)
			v.expira_post = time.monotonic() + min(8, max(3.2, len(v.text_post) / 20.0))
			return True
		return False


def esecNativ(generatie, detaliu=None):
 leg = _pagini.get(generatie)
 if not leg:
  return None
 v,canal,epoch=leg[:3]
 if nativa() is not v or canal!=v.canal_prioritate or epoch!=getattr(v,'epoca_nativa',0):
  _pagini.pop(generatie,None)
  return []
 count = leg[3] if len(leg) > 3 else 1
 leg[0].traducere_detaliu = dict(detaliu or {})
 rezultatNativ(generatie, [])
 text = mesaj("traducere", detaliu)
 # DUB1912A: a status line in place of a cue is never read aloud by the dubbing (loaded only when the dubbing is on)
 dub = sys.modules.get("Components.HdsDublaj")
 if dub is not None and hasattr(dub, "nuCiti"):
  dub.nuCiti(text)
 return [text] + [""] * (max(1, count) - 1)


def incearca():
	from Components import HdsPisteLimbi as P
	p = P.infobarActiv()
	v = legaturaLaCerere(p)
	if v is None:
		return False
	_proba.update(text="", lucreaza=True, pana=time.monotonic() + 30)
	v.proba_pana = time.monotonic() + 15
	v.canal_proba = None
	v.doar_proba = v.lucrator is None
	v.trezeste()
	v.pasSigur()
	return True


def activ():
	return _activ


def legaturaLaCerere(owner):
	v = getattr(owner, "hdsVorbire", None)
	if v is None and getattr(owner, "hdsPistePornire", None):
		return owner.hdsPistePornire.vorbireAcum()
	return v


def alesPeCanal(owner):
	manual = getattr(owner, "_hds_vorbire_manuala", None)
	if not manual:
		return False
	ref = owner.session.nav.getCurrentlyPlayingServiceReference()
	return bool(ref and ref.toString() == manual)


def selectata(owner):
	# Manual selection counts before the first audio packet. A worker
	# draining after a zap belongs to the previous service.
	v = getattr(owner, "hdsVorbire", None)
	if alesPeCanal(owner):
		return numaiVorbirea(owner) or not (v and getattr(v, "post_activ", False) and v.postulAreText())
	if not v or not v.lucrator or v.doar_proba or not v.semn:
		return False
	ref = owner.session.nav.getCurrentlyPlayingServiceReference()
	return bool(ref and v.semn[0] == ref.toString())


def _P():
	from Components import HdsPisteLimbi
	return HdsPisteLimbi


def numaiVorbirea(owner):
	"""speech asked for on this channel, and the subtitle of the station is not to be used for it"""
	manual = getattr(owner, "_hds_vorbire_manuala", None)
	return bool(manual and (getattr(owner, "_hds_vorbire_numai", None) == manual or not _P().postulIntai()))


def alege(infobar):
	ref = infobar.session.nav.getCurrentlyPlayingServiceReference()
	if ref is None:
		return False
	v = legaturaLaCerere(infobar)
	if v is None:
		return False
	# SPS2112A: chosen while the subtitle of the station gives text: the person wants the speech instead of it
	numai = {"numai": True} if v.postulAreText() else {}
	if not V.salveaza({}, canal=cheie(ref, V._date.copie or {}), **numai):
		return False
	infobar._hds_vorbire_manuala = ref.toString()
	infobar._hds_vorbire_numai = ref.toString() if numai or not _P().postulIntai() else None
	infobar._hds_vorbire_automata = None
	puneNativa(infobar, None)
	v.bifat = None
	v.anulat = v.esec = None
	v.invalideazaNativa()
	v.trezeste()
	return True


def comutaCanal(owner):
	"""Return the new channel choice, or None if the change could not be saved."""
	from Components import HdsPisteLimbi as P
	ref = owner.session.nav.getCurrentlyPlayingServiceReference()
	if not ref or V.stareSalvare()["salveaza"]:
		return None
	if selectata(owner):
		if not P.noteazaSubtitrare(owner.session, None):
			return None
		# The worker's cached channel choices can lag behind the saved stop.
		v = getattr(owner, "hdsVorbire", None)
		if v:
			v.anulat = ref.toString()
		return False
	return True if alege(owner) else None


def stare():
	v = activ()
	if v is None:
		from Components import HdsPisteLimbi as P
		v = getattr(P.infobarActiv(), "hdsVorbire", None)
	s = V.initConfig()
	cfg = V._date.copie or {}
	from Components import HdsVorbireLocala as L
	from Components import HdsVorbireCasa as C
	owner = getattr(v, "owner", None)
	reader = getattr(v, "cititor", None)
	worker = getattr(v, "lucrator", None)
	versiune, diagnostic = getattr(worker, "diagnostic", (None, {}))
	clocks = None
	if owner is not None and hasattr(v, "ceasuri"):
		clocks = v.ceasuri(owner.session.nav.getCurrentService())
	cauza = getattr(v, "sunet_cauza", None)
	ref = owner.session.nav.getCurrentlyPlayingServiceReference() if owner is not None else None
	cauza = cauza[1] if cauza and ref is not None and cauza[0] == ref.toString() else ""
	return dict({"result": True, "pornit": s.pornit.value, "serviciu": s.serviciu.value, "limba": s.limba.value,
		"numai_alese": s.numai_alese.value, "intai_postul": _P().postulIntai(), "pe_canal": alesPeCanal(owner),
		"recunoastere": s.recunoastere.value, "limba_vorbirii": s.limba_vorbirii.value,
		"local": C.stare() if s.recunoastere.value == "casa" else L.stare(),
		"mesaj_local": C.mesaj() if s.recunoastere.value == "casa" else L.mesaj() if s.recunoastere.value in ("automat", "receptor") else "",
		"limbi_receptor": L.textLimbi(),
		"automat": bool(not s.numai_alese.value and v and getattr(owner, "_hds_vorbire_automata", None) and
			getattr(owner, "_hds_vorbire_automata", None) == v.canal_prioritate and not getattr(v, "suspendat", False)),
		"text": textCurent(v), "motiv": v.motiv if v else "oprit",
		"sunet_sursa": getattr(reader, "filtru", ""),
		"sunet_octeti": getattr(reader, "octeti", 0),
		"sunet_ceasuri": clocks,
		"sunet_cauza": cauza,
		"traducere": detaliuTraducere(v),
		"diagnostic_vorbire": dict(diagnostic) if versiune == getattr(worker, "versiune", None) else {},
		"intarziere": round(v.intarziere, 1) if v else 0,
		"indiciu": bool(v and v.lucrator and v.text and time.monotonic() - v.pornit_la < 8),
		"proba": {"text": _proba["text"] if time.monotonic() < _proba["pana"] else "", "lucreaza": _proba["lucreaza"]}, "confidentialitate": V.confidentialitate(), "configurare": "/translation-configuration",
		"sursa": "post" if v and getattr(v, "post_activ", False) else "vorbire",
		"chei": {c["serviciu"]: bool(c.get("cheie")) for c in cfg.get("recunoastere", [])},
		"modele_oprite": V.modeleOprite()}, **V.stareSalvare())


def textModel(cu_alt=True):
	"""AS461: the message for a service whose model is turned off in the user's account (the step included), and with
	cu_alt who listens meanwhile (another service with a key); "" when no model is off"""
	m = V.modelOpritAcum()
	return V.textModelOprit(m[0], m[1], m[2] if cu_alt else None) if m else ""


def date(cale=""):
	cfg = V.configuratie()
	if cale.startswith("/"):
		cfg["film"] = cale
	return V._date.cere(cfg)


def cheie(ref, cfg):
	from Components import HdsPisteLimbi as P
	return cfg.get("cheie_film") if ref.getPath().startswith("/") else P.cheieCanal(ref)


def pistaAuzita(leg, service, canal):
	"""number of the sound track that is heard; while the player starts again, the one before"""
	try:
		from Components import HdsPisteLimbi as P
		pista = P.audioTracks(service).getCurrentTrack()
	except Exception:
		pista = -1
	vechi = getattr(leg, "pista_auzita", (None, 0))
	if pista < 0:
		pista = vechi[1] if vechi[0] == canal else 0
	leg.pista_auzita = (canal, pista)
	return pista


def puneNativa(owner, pista):
	from Components import HdsPisteLimbi as P
	v = getattr(owner, "hdsVorbire", None)
	curenta = getattr(owner, "selected_subtitle", None)
	if v and (not curenta or not P.aceeasiSubtitrare(curenta, pista)):
		v.epoca_nativa = getattr(v, "epoca_nativa", 0) + 1
		v.text_post = ""
		v.expira_post = 0
	precedent = V._alegere_nativa
	V._alegere_nativa = True
	try:
		return P._pune(owner, pista)
	finally:
		V._alegere_nativa = precedent


def caleAudio(canal, cale, pid, demux):
	# Service type 1 includes local transport-stream playback, not playbin.
	if canal.split(":", 1)[0] == "1":
		return "dvb" if pid > 0 and demux is not None else None
	return "player" if "://" in cale or cale.startswith("/") else None


def fluxLocal(canal, pid, lucrator):
	"""SUB1812B: a factory of the reader of the image's local stream (HdsVorbireSunet.FLUX_PORT) for this DVB channel and
	audio PID, used by HdsVorbireSunet.Cititor only on a scrambled channel without PCM; None without a DVB reference or PID"""
	if not canal.startswith("1:") or not isinstance(pid, int) or not 0 < pid < 0x1FFF:
		return None

	def fabrica():
		from Components import HdsRadioAnaliza as A, HdsVorbireSunet as S
		sursa = A.SursaHttp("http://127.0.0.1:%d/%s" % (S.FLUX_PORT, canal), pid)
		sursa.adresa = ("127.0.0.1", S.FLUX_PORT, "/" + canal)	# adresa_releu knows only the DAB+ / DVB-T2 paths
		sursa.de_la_pes = True		# the stream is joined in the middle of a PES
		sursa.leaga_oprirea(lucrator.stop)
		return V.Cititor(sursa, lucrator, ts_permis=True)	# no data for 4 s ends it (no reopening loop)
	return fabrica


def demuxCitire(demux, fisier=False):
	"""(the demux speech reads the audio PID from, True when it is not the decoder's): on HiSilicon another demux of
	DEMUX_ALTE (the decoder's demux gives the PID to a second filter only by taking it from the decoder), elsewhere the
	decoder's own. (None, False) on HiSilicon for a recording played from a file: only its playback demux gets the
	file, and that is the decoder's."""
	if V.placaHisilicon():
		if fisier:
			return None, False
		for d in DEMUX_ALTE:
			if d != demux:
				return d, True
	return demux, False


def sursaDvb(pid, adapter, demux, ts):
	from Components import HdsRadioAnaliza as A
	sursa = A.SursaDemux(pid, [A.DEMUX % (adapter, demux)])
	if ts:
		sursa.iesire = A.DMX_OUT_TSDEMUX_TAP
		return SursaTs(sursa)
	return sursa


def tvStins():
	"""the TV is off, seen through the HDMI driver, and /ecran open nowhere (Components/HdsStandbyTv); False when it cannot be known"""
	try:
		from Components import HdsStandbyTv
		return bool(HdsStandbyTv.nimeniNuSeUita())
	except Exception:
		return False


class SursaTs(object):
	# The loop supplies TS from its playback demux. Feed the existing reader
	# PES bytes from its first read; never ask it to open a second PES filter.
	def __init__(self, sursa):
		self.sursa = sursa
		self.cai, self.pid = sursa.cai, sursa.pid
		self.filtru = None

	def deschide(self, cale):
		from Components.HdsRadioAnaliza import FiltruTs
		self.filtru = FiltruTs(self.pid)
		return self.sursa.deschide(cale)

	def citeste(self, ms):
		return self.filtru.adauga(self.sursa.citeste(ms), continuitate=True)

	def inchide(self):
		self.sursa.inchide()
		self.filtru = None


# a page that only says there are subtitles ("Untertitel fuer Gehoerlose", "Subtitles by ..."), in a few words
ANUNT = re.compile(r"\b(?:untertitel\w*|ut|subtit\w*|sous-titr\w*|sottotitol\w*|subt[ií]tul\w*|legend\w*|ondertitel\w*|undertekst\w*|"
	r"undertitl\w*|tekstity\w*|napisy|titulky|titlov\w*|felirat\w*|altyaz\w*|υπότιτλ\w*|субтитр\w*)\b", re.I)
ANUNT_CUVINTE = 8


def eAnunt(text):
	cuvinte = re.findall(r"[^\W\d_]{2,}", text)
	return not cuvinte or (len(cuvinte) <= ANUNT_CUVINTE and ANUNT.search(text) is not None)


class Prioritate(object):
	"""SPS2112A: when the subtitle of the station is the source and when the speech is. A subtitle has content while its text
	changes: a page that stays the same (a notice) or is empty does not count."""
	INCEPUT = 25.0		# a channel with subtitles: this long for their first text
	LISTA_S = 5.0		# the list of the channel comes a moment after the picture: speech begun before it waits again
	TACERE = 60.0		# after real subtitles: a quiet scene is not the end of them
	TACERE_PRIMA = 20.0	# a single text and then nothing is not a subtitle yet
	POZA = "\u25a0"		# a visible picture page, not read (yet) as text

	def __init__(self):
		self.inceput = None
		self.ultima = None		# the last text that counts
		self.text = None
		self.diferite = 0		# different texts, without a long break
		self.vorbire = False

	def pagina(self, texte, acum, doar_text=False):
		text = " ".join(" ".join(t.split()) for t in texte if isinstance(t, str) and t.strip())
		if not text:
			return False
		if text == self.POZA:
			if doar_text:
				return False		# the voice needs its words: they come next, from the OCR
		elif text == self.text or eAnunt(text):
			return False
		else:
			self.text = text
		if self.ultima is None or acum - self.ultima > self.TACERE:
			self.diferite = 0
		self.diferite += 1
		self.ultima = acum
		self.vorbire = False
		return True

	def areText(self, acum):
		return self.ultima is not None and acum - self.ultima < (self.TACERE if self.diferite > 1 else self.TACERE_PRIMA)

	def prefera(self, acum, piste):
		"""True: the speech is recognised now (and goes on until the station sends text)"""
		if self.inceput is None:
			self.inceput = acum
		if self.areText(acum):
			return False
		trecut = acum - self.inceput
		if self.ultima is not None or not piste or trecut >= self.INCEPUT:
			self.vorbire = True
		elif trecut < self.LISTA_S:
			self.vorbire = False
		return self.vorbire


class Cautare(object):
	"""which subtitle of the station is tried, best first; the speech goes on meanwhile"""
	PRIMA_S = 10.0		# a track on its first turn
	TINTA_S = 25.0		# one in the language of the person deserves the whole wait
	RAR_S = 90.0		# the best one, on its later turns: the others have a short turn between them
	RENUNTA_S = 300.0	# a track that has given text is left only after this long without any

	def __init__(self):
		self.incercate = {}		# track -> how many times it was put
		self.curenta, self.de_la = None, 0.0

	@staticmethod
	def ordinea(piste, tinta, sunet, limba):
		"""the language of the person, the one of the sound (a page without a language is taken as such), the others; text before pictures"""
		def cheia(p):
			l = limba(p)
			return (0 if l and l == tinta else 1 if not l or l == sunet else 2, 1 if int(p[0]) == 0 else 0)
		return sorted(piste, key=cheia)

	def alege(self, acum, piste, curenta, ultima, eTinta=lambda p: False):
		"""the track to put now, None: nothing to change"""
		if not piste:
			return None
		semn = curenta[:4] if curenta else None
		if semn != self.curenta:
			self.curenta, self.de_la = semn, acum
			if semn:
				self.incercate.setdefault(semn, 1)
		if semn is not None:
			if len(piste) < 2 and piste[0][:4] == semn or (ultima is not None and acum - ultima < self.RENUNTA_S):
				return None
			noi = [p for p in piste if p[:4] not in self.incercate]
			prima = piste[0][:4] == semn
			if acum - self.de_la < (self.RAR_S if prima and not noi else self.TINTA_S if eTinta(curenta) else self.PRIMA_S):
				return None
			if not noi and not prima:
				piste = piste[:1]
		pista = min((p for p in piste if p[:4] != semn), key=lambda p: self.incercate.get(p[:4], 0), default=None)
		if pista is not None:
			self.incercate[pista[:4]] = self.incercate.get(pista[:4], 0) + 1
			self.curenta, self.de_la = pista[:4], acum
		return pista


def nativa():
	from Components import HdsPisteLimbi as P
	v = getattr(P.infobarActiv(), "hdsVorbire", None)
	manual = bool(v and getattr(v.owner, "_hds_vorbire_manuala", None) == v.canal_prioritate)
	if manual and numaiVorbirea(v.owner):
		return None
	if v and getattr(v, "nativ_ok", False) and (V.initConfig().pornit.value or manual or
			getattr(v.owner, "_hds_vorbire_automata", None) == v.canal_prioritate):
		if getattr(v, "versiune_cfg", V._date.versiune) != V._date.versiune:
			return None
		ref = v.owner.session.nav.getCurrentlyPlayingServiceReference()
		if ref and ref.toString() == v.canal_prioritate:
			v.actualizeazaSalt(v.owner.session.nav.getCurrentService())
			return v if v.nativ_ok else None
	return None


def pagina(texte, legatura=None):
	v = nativa()
	if legatura is not None and (v is not legatura[0] or v.canal_prioritate != legatura[1] or (len(legatura) > 2 and getattr(v, "epoca_nativa", 0) != legatura[2])):
		return None
	if v:
		v.inghite = False
		if v.prioritate.pagina(texte, time.monotonic(), doar_text=_P().vocea() is not None):
			if v.lucrator or v.avans is not None:
				V._jurnal("the station's subtitle has text: the speech is not recognised any more on %s" % str(v.canal_prioritate)[:80])
			v.opreste()
			v.nativ_ok = v.post_activ = True
			v.motiv = "post"
		elif v.lucrator and any(isinstance(t, str) and t.strip() for t in texte) and texte != [Prioritate.POZA]:
			v.inghite = True		# a notice, or the same page again: not in place of what is being said
	return v


def textCotaZilnica():
	pana = V.cotaZilnica()
	if not pana:
		return ""
	ora = time.strftime("%H:%M", time.localtime(time.time() + pana - time.monotonic()))
	return _t("Un model Gemini a atins limita zilnică. Cota se reînnoiește la %s (ora locală).") % ora


def pozitieFilm(service):
	"""the place in the film in seconds, None when the player does not say"""
	try:
		eroare, pozitie = service.seek().getPlayPosition()
	except Exception:
		return None
	return None if eroare or type(pozitie) is not int or pozitie < 0 else pozitie / 90000.0


def cotaDeSpus(v):
	"""PRP2112A: (service, seconds left, daily, name of the service that works meanwhile) for the limit worth a window, or
	None: a service completely out for the day, or every service paused by quota"""
	acum = time.monotonic()
	T = V._traducere()
	cfg = V._date.copie or {}
	cu_cheie = [c for c in cfg.get("recunoastere", ()) if c.get("cheie")]
	gemini = [c for c in cu_cheie if c["serviciu"] == "gemini"]
	pana = V.cotaGemini([T._amprenta(k) for k in gemini[0].get("chei") or [gemini[0]["cheie"]]], acum) if gemini else 0
	p = V.pauzaCota()
	if not pana and not p:
		return None
	blocat = getattr(getattr(getattr(v, "lucrator", None), "motor", None), "blocat", {})
	serv = "gemini" if pana else p[1]
	alt = "" if p else next((T.numeServiciu("openai", adresa=c.get("adresa")) if c["serviciu"] == "grok" else
		T.numeServiciu(c["serviciu"]) for c in cu_cheie if c["serviciu"] != serv and blocat.get(c["serviciu"], 0) - acum < 120), "")
	return serv, (pana - acum) if pana else p[0], bool(pana), alt


def rezervaDeSpus(v):
	"""AVA2112A: the same for a paid reserve that listened as long as it may in a day (HdsVorbire.REZERVA_ZI_S)"""
	T = V._traducere()
	cu_cheie = [c for c in (V._date.copie or {}).get("recunoastere", ()) if c.get("cheie")]
	s = V.rezervaTerminata(cu_cheie)
	if not s:
		return None
	from Components.HdsCoteSpuse import panaLaMiezulNoptii
	nume = {c["serviciu"]: T.numeServiciu("openai", adresa=c.get("adresa")) if c["serviciu"] == "grok" else T.numeServiciu(c["serviciu"]) for c in cu_cheie}
	pana = V.cotaGemini([T._amprenta(k) for c in cu_cheie if c["serviciu"] == "gemini" for k in c.get("chei") or [c["cheie"]]], time.monotonic())
	alt = next((nume[x] for x in nume if x != s and not (x == "gemini" and pana)), "")
	return nume[s], panaLaMiezulNoptii() + 5, alt


def textCota():
	"""Describe a full pause or a daily limit while other models still work."""
	p = V.pauzaCota()
	if not p:
		return textCotaZilnica()
	if p[1] == "gemini" and abs(V._cota["pana"] - V.cotaZilnica()) < 2:
		ora = time.strftime("%H:%M", time.localtime(time.time() + p[0]))
		return _t("Modelele Gemini au atins limita zilnică. Reîncerc la %s (ora locală).") % ora
	T = V._traducere()
	ora = time.strftime("%H:%M", time.localtime(time.time() + p[0]))
	pana = _t("cota terminată până la %s") % ora
	return "%s: %s\n%s. %s" % (_t("Subtitrări din vorbire"), T.textEroare(T.E_COTA, p[1]),
		pana[:1].upper() + pana[1:], _t("Poți aștepta sau poți alege alt serviciu în „Subtitrări din vorbire”."))


def detaliuTraducere(v):
	worker = getattr(v, "lucrator", None)
	translator = getattr(getattr(worker, "motor", None), "tr", None)
	return dict(getattr(translator, "eroare_integrala", {}) or getattr(v, "traducere_detaliu", {}) or {})


def textSunet(cauza=""):
	"""SUB1812A: the "no sound" text for the reason recorded on the channel ("" or unknown: the general text)"""
	texte = {
		"criptat": _t("Canalul este criptat și pe receptorul acesta nu pot lua o copie a sunetului pentru subtitrări. Pe canalele necriptate subtitrările din vorbire merg."),
		"paza": _t("Am oprit citirea sunetului pentru subtitrări, fiindcă pe receptorul acesta îți oprea sunetul canalului. Revine după repornirea interfeței."),
		"receptor": _t("Nu am acum o cale liberă spre sunetul canalului pentru subtitrări. Reîncerc singur."),
		"format": _t("Sunetul canalului vine într-un format pe care nu îl pot citi pentru subtitrări. Reîncerc singur."),
		"ocupat": _t("Sunetul canalului este folosit acum de o înregistrare sau de o redare. Reîncerc singur după ce se eliberează."),
		"alt_tuner": _t("Copia sunetului venea de pe alt tuner, nu de pe canalul tău. Reîncerc singur."),
		"copie_criptata": _t("Canalul se decriptează, dar copia sunetului pentru subtitrări vine încă criptată. Reîncerc singur."),
		"internet": _t("Fluxul nu îmi dă încă sunetul pentru subtitrări. Reîncerc singur. Poți încerca alt canal."),
	}
	return texte.get(cauza) or _t("Nu primesc sunetul canalului pentru subtitrări. Reîncerc singur. Poți încerca alt canal sau verifica Setări > Sunet și subtitrări.")


def mesaj(motiv, detaliu=None, cauza=None, ascuns=True):
	# TRS1912A: ascuns=False when the untranslated text is shown: only the real reason, without "stays hidden"
	if motiv == "traducere" and not ascuns:
		if detaliu and detaliu.get("serviciu"):
			return mesaj(motiv, detaliu, cauza).replace(" " + _t("Reîncerc automat; textul netradus rămâne ascuns."), "")
		return ""
	if motiv == "traducere" and detaliu and detaliu.get("serviciu"):
		T = V._traducere()
		serv, fel, cod = detaliu["serviciu"], detaliu.get("fel"), detaliu.get("http")
		if serv == "hds" and cod:
			base = _t("Serviciul HD Satelit este indisponibil acum (HTTP %d).") % cod
		elif fel == T.E_TERMEN:
			base = _t("%s nu a răspuns la timp.") % T.numeServiciu(serv)
		elif fel == T.E_RETEA:
			base = _t("Conexiunea cu %s nu este disponibilă acum.") % T.numeServiciu(serv)
		elif fel == T.E_RASPUNS and not cod:
			return T.numeServiciu(serv) + ": " + _t("Traducerea a venit incompletă. Reîncerc automat.")
		else:
			base = T.textEroare(fel, serv, cod)
			if cod and str(cod) not in base:
				base += " (HTTP %d)" % cod
		return base + " " + _t("Reîncerc automat; textul netradus rămâne ascuns.")
	if motiv == "model":
		return textModel(cu_alt=False) or mesaj("serviciu")
	if motiv == "cota":
		return textCota() or mesaj("serviciu")
	if motiv in ("ascult", "serviciu") and V.cotaZilnica():
		return textCotaZilnica()
	if motiv == "tinta":
		return _t("Pista audio este deja în limba aleasă. Traducerea din vorbire este în pauză.")
	if motiv == "sunet":
		return textSunet(cauza or "")
	return {"ascult": _t("Ascult sunetul canalului."), "cheie": _t("Pune întâi cheia: deschide configurarea de mai jos."),
		"post": _t("Subtitrarea postului are prioritate."),
		"nucleu": _t("Redarea acestui film are nevoie de actualizarea nucleului imaginii."),
		"serviciu": _t("Serviciile nu au răspuns la timp sau nu mai au cotă. Reîncerc singur."),
		"traducere": _t("Traducerea nu este disponibilă acum. Reîncerc automat; textul netradus rămâne ascuns."),
		"oprit": _t("Subtitrările din vorbire sunt oprite.")}.get(motiv, "")


class Legatura(object):
	def __init__(self, infobar):
		from enigma import eTimer
		self.owner = infobar
		self.lucrator = self.cititor = self.widget = self.tap_info = None
		self.semn = self.anulat = self.bifat = None
		self.text = ""
		self.audio_asteapta = []
		self.interval_afisat = None
		self.motiv = "oprit"
		self.expira = self.intarziere = self.pornit_la = 0
		self.proba_pana = 0
		self.doar_proba = False
		self.prioritate = Prioritate()
		self.canal_prioritate = None
		self.nativ_ok = self.post_activ = False
		self.piste_post, self.piste_la = [], 0.0
		self.origine_nativa = None
		self.ultima_auto = None
		self.pcm = bytearray()
		self.cadre = None
		self.lipsa = None
		self.lipsa_anuntata = None
		self.timer = eTimer()
		self.timer.callback.append(self.pasSigur)
		from Components.config import config
		config.misc.standbyCounter.addNotifier(self.opreste, initial_call=False)
		infobar.onClose.append(self.inchide)
		infobar.session.nav.record_event.append(self.laInregistrare)
		s = V.initConfig()
		automat = s.pornit.value and not s.numai_alese.value
		if automat:
			V._traducere().puneLegatura()
		self.pas_ms = PAS_MS if automat else 0
		try:
			s.pornit.addNotifier(self.laPornire, initial_call=False)
			s.numai_alese.addNotifier(self.laPornire, initial_call=False)
		except Exception:
			pass
		if self.pas_ms:
			self.timer.start(self.pas_ms)

	def trezeste(self):
		"""The normal step again (speech turned on, a key check): at once, every PAS_MS."""
		timer = getattr(self, "timer", None)
		if timer is not None and getattr(self, "pas_ms", PAS_MS) != PAS_MS:
			self.pas_ms = PAS_MS
			timer.start(PAS_MS)

	def laPornire(self, element):
		s = V.initConfig()
		if (s.pornit.value and not s.numai_alese.value) or alesPeCanal(self.owner):
			V._traducere().puneLegatura()
			self.trezeste()
		else:
			self.restauraNativa()
			self.suspenda()
			self.timer.stop()
			self.pas_ms = 0

	def rar(self):
		"""Stopped: no periodic reading; notifier or probe wakes it up."""
		timer = getattr(self, "timer", None)
		if timer is not None:
			self.pas_ms = 0
			timer.stop()

	def laInregistrare(self, *args):
		if self.intarziat() is None:
			self.suspenda()

	def intarziat(self):
		"""IAT2112A: the delay of this screen while its picture is behind the tuner (the sound comes from the end of its
		buffer, no filter of the receiver is open), else None"""
		i = getattr(self.owner, "hdsIntarziere", None)
		return i if i is not None and i.stare != "oprit" else None

	def poateIntarzia(self, canal):
		"""speech on this channel can listen without a filter of the receiver: a recording does not stop it"""
		from Components import HdsImagineIntarziata as I
		return bool(canal and I.sincronizat() and I.pentru(self.owner).sePoate(canal))

	def inchide(self):
		self.restauraNativa()
		self.suspenda()
		self.timer.stop()
		from Components.config import config
		config.misc.standbyCounter.removeNotifier(self.opreste)
		try:
			V.initConfig().pornit.removeNotifier(self.laPornire)
			V.initConfig().numai_alese.removeNotifier(self.laPornire)
		except Exception:
			pass
		events = self.owner.session.nav.record_event
		if self.laInregistrare in events:
			events.remove(self.laInregistrare)
		self.widget = None
		self.timer.callback.remove(self.pasSigur)

	def _fraze(self, face=False):
		"""PRP2112A: the whole sentences of this screen when their words come from speech (or made now, face=True)"""
		from Components import HdsFraze
		f = HdsFraze.pentru(self.owner, face)
		return f if f is not None and (face or f.sursa_fel == "vorbire") else None

	# AVA2112A: a film without subtitles is written down ahead of the picture (Components/HdsVorbireAvans.py), from its source
	avans = None

	def _inAvans(self, service, ref, canal, cfg, tinta):
		"""True when the text of this film comes from the work done ahead: nothing is listened to here"""
		a = self.avans
		pista = pistaAuzita(self, service, canal)
		semn = (canal, tinta, getattr(self, "versiune_cfg", None), pista)		# JFA2112A: another sound track is another speech
		if a is None or self.semn_avans != semn:
			if getattr(self, "fara_avans", None) == semn:
				return False
			self.opresteAvans(True)
			from Components import HdsVorbireAvans as Av, HdsSunetAvans as Sa
			lipsa, sursa = "", None
			if cfg.get("unde", "internet") == "casa":
				lipsa = "the computer in the house listens"
			elif cfg.get("unde") != "receptor" and not any(c.get("cheie") for c in cfg.get("recunoastere", ())):
				lipsa = "no service with a key"
			else:
				sursa = Sa.sursa(ref.getPath(), pista)
				if sursa is None:
					lipsa = "its sound cannot be read besides the player"
			acum = time.monotonic()
			if not lipsa and not self.eFilm():
				# a film from a server says its length only a moment after it starts (.129, a 4 minute film from Emby, 21.12)
				if getattr(self, "avans_asteapta", (None, 0))[0] != semn:
					self.avans_asteapta = (semn, acum)
				if acum - self.avans_asteapta[1] < LUNGIME_S:
					self.motiv = "ascult"
					return True
				lipsa = "it has no length"
			if lipsa:
				if self.eFilm():
					V._jurnal("the speech of %s is not written down ahead: %s" % (canal[:80], lipsa))
				self.fara_avans = semn
				return False
			if self.lucrator or self.cititor:
				self.opreste()
			self.semn_avans = semn
			self.avans = Av.Afisare(self.owner, Av.filmul(sursa, dict(cfg, tinta=tinta), ref.getName() or ""))
			self.avans.film.permis = False
			self.avans_de = acum
			V._jurnal("the speech of %s is written down ahead of the picture" % canal[:80])
		a = self.avans
		a.pauza = False
		if not a.film.permis:
			# its subtitles come a moment later than the picture (the files next to it, those of the server): a service is asked only
			# when there is none (.129, 21.12: three minutes of sound were sent for a film with a subtitle inside)
			a.film.permis = time.monotonic() - self.avans_de >= SUBTITRARI_S and self.subtitrariStiute()
		if a.film.oprit and a.film.motiv == "sunet":
			# its sound cannot be read from the source: the usual way, from what the player decodes
			self.opresteAvans()
			self.fara_avans = semn
			return False
		if a.film.oprit:
			self.opresteAvans()		# left alone for a while (another screen): taken up again at the next step
			return True
		if a.film.vreaLocal() and time.monotonic() >= getattr(self, "local_avans_la", 0):
			# the services on the internet have no quota left, or the user wants the receiver: its own recognition (PRP2112A)
			self.local_avans_la = time.monotonic() + 2.0
			a.film.pregatesteLocal(a.film.limba or self.limbaPistei(service, canal))
		self.motiv = "ascult" if a.film.local is not None else a.film.lipsa() or "ascult"
		self.esec = self.sunet_cauza = None
		return True

	def subtitrariStiute(self):
		"""the subtitles next to the film that plays were looked for (Components/HdsSubtitrariFilm.py; a few seconds at most)"""
		try:
			from Components import HdsSubtitrariFilm as SF
			return SF.pregatit(self.owner.session)
		except Exception as e:
			V._jurnal("subtitles of the film: %s" % e.__class__.__name__)
			return True

	def opresteAvans(self, tot=False):
		"""`tot`: the text of this film is not needed any more; else (another screen in front) the work goes on for a while"""
		if self.avans is not None:
			if tot:
				self.avans.film.opreste()
			self.avans.opreste()
			self.avans = None

	def opreste(self, *args, pastreaza_proba=False):
		global _activ
		self.opresteAvans()
		f = self._fraze()
		if f is not None and f.canal is not None:
			f.goleste("speech off")
		self.audio_asteapta = []
		self.interval_afisat = None
		self.intarziere = 0
		if self.lucrator:
			self.lucrator.opreste()
			_vechi.append((self.lucrator, self.cititor))
		if self.tap_info is not None:
			inchideTapCandGata(self.lucrator, self.cititor, self.tap_info)
			self.tap_info = None
		self.lucrator = self.cititor = None
		self.nativ_ok = self.post_activ = False
		if self.proba_pana and not pastreaza_proba:
			_proba["lucreaza"] = False
			self.proba_pana = 0
		self.semn = None
		self.pcm.clear()
		self.cadre = None
		self.sterge(vocea=True)
		if _activ is self:
			_activ = None

	def sterge(self, vocea=False):
		"""take the text off the screen; vocea=True (stop, zap, jump) also stops the dubbing voice. DUB1912A (Eduard
		18.12 20:08, cut cues): when a text only expires on screen the voice finishes the cue; clearPage would also
		send the dubbing a cancel (eSubtitleWidget::speech -1), so the widget is only hidden then."""
		if vocea and getattr(self, "text", ""):
			dub = sys.modules.get("Components.HdsDublaj")
			if dub:
				dub.opreste("film")
		self.text = ""
		if self.widget is not None:
			if getattr(self, "aratat", True):
				# only what was shown: the step calls this ten times a second while the station subtitle is on
				if vocea:
					self.widget.clearPage()
				self.widget.hide()
				self.aratat = False

	def mesajLipsa(self):
		# A missing key affects all channels. Only a key or settings change warrants another prompt.
		canal = getattr(self, "lipsa", None)
		if canal is None or getattr(self, "lipsa_anuntata", None) == V._epoca_modele[0]:
			return
		if time.monotonic() < V._cheie_asteptata or getattr(self.owner.session, "current_dialog", self.owner) is not self.owner:
			return
		from Tools import Notifications
		from Screens.MessageBox import MessageBox

		def raspuns(deschide=False):
			if deschide:
				from Screens.HdsVorbire import HdsVorbire
				Notifications.AddNotification(HdsVorbire)

		Notifications.AddNotificationWithIDCallback(raspuns, "HdsVorbireCheie", MessageBox,
			text=V.textLipsaCheie(), type=MessageBox.TYPE_INFO, timeout=LIPSA_S, timeout_default=False,
			list=[(_t("Arată codul QR și setările"), True), (_t("Închide"), False)])
		self.lipsa_anuntata = V._epoca_modele[0]
		V._jurnal("missing key message shown on %s" % canal)

	def restauraNativa(self):
		# VRT0712A: the origin stays until pas() takes a new one (another channel, speech on again): at every stop on this
		# channel (PiP, a recording, standby, speech off) a track the rotation put is taken away. Before, the first stop
		# used it up and a track the rotation put after it stayed on, then counted as the person's choice.
		origine = getattr(self, "origine_nativa", None)
		if origine and getattr(self, "ultima_auto", None):
			from Components import HdsPisteLimbi as P
			ref = self.owner.session.nav.getCurrentlyPlayingServiceReference()
			cur = getattr(self.owner, "selected_subtitle", None)
			if ref and ref.toString() == origine[0] and self.owner.subtitles_enabled and cur and P.aceeasiSubtitrare(cur, self.ultima_auto):
				puneNativa(self.owner, origine[2] if origine[1] else None)
			self.ultima_auto = None

	def pasSigur(self):
		self.lipsa = None
		try:
			self.pas()
		except Exception as e:
			self.suspenda()
			self.motiv = "sunet"
			try:
				import os
				import traceback
				f = traceback.extract_tb(e.__traceback__)[-1]
				self.jurnalSunet("step", "%s: %s at %s:%d" % (e.__class__.__name__, str(e)[:120], os.path.basename(f[0]), f[1]))
			except Exception:
				pass
		try:
			self.mesajLipsa()
			self.mesajModel()
			if self.lucrator and V.cotaZilnica():
				self.mesajCota()
			self.mesajSunet()
			self.mesajTraducere()
		except Exception as e:
			self.jurnalSunet("message", "%s: %s" % (e.__class__.__name__, str(e)[:120]))

	def mesajModel(self):
		# AS461: the service refused with the model turned off in the user's account (Groq: Whisper blocked at the
		# organization level; the key is good). Told once on the TV with the exact step, while the person watches (as
		# the missing-key message), also when another service listens meanwhile; again after a key or setting change.
		oprite = V.modeleOprite()
		if not oprite or getattr(self.owner.session, "current_dialog", self.owner) is not self.owner:
			return
		serv = sorted(oprite)[0]
		semn = (V._epoca_modele[0], serv, oprite[serv])
		if semn in _model_aratat:
			return
		_model_aratat.add(semn)
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(textModel(), MessageBox.TYPE_INFO, MODEL_S, "HdsVorbireModel")
		V._jurnal("model turned off message shown: %s %s" % (serv, oprite[serv]))

	def suspenda(self):
		if not getattr(self, "suspendat", False):
			self.invalideazaNativa()
		self.suspendat = True
		self.opreste()

	def _audioInTinta(self, service, canal, tinta):
		"""Recheck metadata after track changes, even when the PID stays the same."""
		from Components import HdsPisteLimbi as P
		acum = time.monotonic()
		semn = (canal, tinta)
		if getattr(self, "pista_tinta", None) != semn or acum >= self.verifica_pista_la:
			self.pista_tinta = semn
			self.verifica_pista_la = acum + 1
			self.in_tinta = False
			try:
				audio = P.audioTracks(service)
				idx = audio.getCurrentTrack()
				if idx >= 0:
					limba = P.limbaAudio(service, idx, audio.getTrackInfo(idx).getLanguage()).strip()
					T = V._traducere()
					if limba.isalpha() or (len(limba) == 5 and limba[2] in "-_"):
						cod = T.cod2(P.limbaCanonica(limba) or limba) if limba.isalpha() else T.cod2(limba)
						self.in_tinta = bool(cod and cod == T.cod2(tinta))
			except (AttributeError, IndexError, TypeError, ValueError, RuntimeError):
				pass
		return self.in_tinta

	def pisteRotatie(self, piste, acum):
		# A native bitmap can be shown as-is. As a translation source it needs
		# a known language and an installed OCR model. Text tracks need neither.
		if piste != self.lista_ocr or acum >= self.reverifica_ocr:
			from Components import HdsPisteLimbi as P
			citibile = []
			for pista in piste:
				if int(pista[0]) == 0:
					limba = P.limbaCanonica(pista[4]) if len(pista) > 4 else None
					if not limba or not P._ocrPoateCiti(limba):
						continue
				citibile.append(pista)
			self.lista_ocr = piste
			self.citibile_ocr = citibile
			self.fara_ocr = {p[:4] for p in piste} - {p[:4] for p in citibile}
			# The first service/model snapshots arrive asynchronously. Retry
			# promptly at startup, then at most once per track interval.
			self.reverifica_ocr = acum + (1 if self.prioritate.inceput is None or
				acum - self.prioritate.inceput < 3 else 10)
		# Translation can be enabled in the middle of a native scan.
		# Release only our own bitmap if it now needs a missing model.
		if self.ultima_auto and self.ultima_auto[:4] in self.fara_ocr:
			self.restauraNativa()
		return self.citibile_ocr

	def pas(self):
		global _activ
		if _proba["pana"] and time.monotonic() > _proba["pana"]:
			_proba.update(text="", lucreaza=False, pana=0)
		from Components import HdsPisteLimbi as P, HdsRadioDate as RD
		from Screens.Standby import inStandby
		s = V.initConfig()
		nav = self.owner.session.nav
		ref_acum = nav.getCurrentlyPlayingServiceReference()
		text_ref = ref_acum.toString() if ref_acum else None
		if text_ref != getattr(self, "canal_vazut", None):
			self.opresteAvans(True)
			# SUB1812A: another channel starts with a clean sound state; nothing seen on the previous one is told here
			self.canal_vazut = text_ref
			self.sunet_cauza = self.ceas_canal = self.fara_cale = None
			self.spus_sunet = None		# a reason is logged again on every visit
			if self.motiv == "sunet":
				self.motiv = "ascult"
		# Even a channel with subtitles off or speech forced ends the previous
		# visit. Those paths return before the native track scan below.
		if getattr(self, "canal_prioritate", None) != text_ref:
			self.canal_prioritate = None
			self.ultima_auto = self.origine_nativa = None
		ales_pe_canal = bool(text_ref and getattr(self.owner, "_hds_vorbire_manuala", None) == text_ref)
		numai_alese = getattr(getattr(s, "numai_alese", None), "value", False)
		automat = bool(not numai_alese and text_ref and getattr(self.owner, "_hds_vorbire_automata", None) == text_ref and
			P.limbaTraducerii() and P.traducerePeCanal())
		# Keep the web test alive through a slow Flash reply, within its result window.
		if self.proba_pana and self.lucrator:
			self.proba_pana = max(self.proba_pana, min(_proba["pana"], self.lucrator.flash_pana))
		proba = self.proba_pana > time.monotonic()
		if self.proba_pana and not proba:
			self.opreste()
			self.motiv = "sunet"
			return
		ceruta = proba or ales_pe_canal or automat or (s.pornit.value and not numai_alese)
		# with the TV off nobody hears or reads it, and a paid service would be paid for nothing (.129, 21.12.2026: Grok listened
		# for hours to a TV in standby); it starts by itself when the TV comes back, like the translation
		tv_stins = ceruta and not proba and tvStins()
		if not ceruta or inStandby or tv_stins or getattr(self.owner.session, "pipshown", False) or \
				(nav.getRecordings() and self.intarziat() is None and not self.poateIntarzia(text_ref)) or P.infobarActiv(self.owner.session) is not self.owner:
			if ceruta:
				self.jurnalAsteapta(text_ref, "standby" if inStandby else "the TV is off" if tv_stins else "picture in picture" if getattr(self.owner.session, "pipshown", False)
					else "a recording" if nav.getRecordings() else "another player is in front")
			self.restauraNativa()
			self.suspenda()
			if not ceruta:
				self.canal_prioritate = None
				self.anulat = self.esec = None
				if not proba and not _proba["pana"]:
					self.rar()
			return
		self.trezeste()
		viteza = getattr(self.owner, "seekstate", None)
		pauza = isinstance(viteza, tuple) and viteza[:3] == (1, 0, 0)
		if isinstance(self.cititor, V.CititorPlayer):
			self.cititor.pauza = pauza
			if pauza and getattr(self.lucrator, "fraze", False):
				return		# PRP2112A: the sentences ready ahead of a paused film wait with it (its clock stands still)
		if pauza and self.avans is not None:
			self.avans.pauza = True		# the lines stay as they are; the work goes on until enough is ready
			return
		if isinstance(viteza, tuple) and viteza[:3] != (0, 0, 0):
			self.suspenda()
			return
		service = nav.getCurrentService()
		ref = nav.getCurrentlyPlayingServiceReference()
		if service is None or ref is None:
			self.suspenda()
			return
		canal = ref.toString()
		# A probe follows decoder changes on this channel only, until its original deadline.
		if proba:
			if getattr(self, "canal_proba", None) not in (None, canal):
				self.opreste()
				return
			self.canal_proba = canal
		if self.lucrator and self.lucrator.stop.is_set():
			self.opreste(pastreaza_proba=proba)
		cfg = date(ref.getPath())
		if cfg is None:
			proba_pana = self.proba_pana
			self.suspenda()
			if proba:
				self.proba_pana = proba_pana
				_proba["lucreaza"] = True
			return
		self.suspendat = False
		if getattr(self, "versiune_cfg", V._date.versiune) != V._date.versiune:
			self.invalideazaNativa()
		self.versiune_cfg = V._date.versiune
		cle = cheie(ref, cfg)
		mem = cfg.get("alegeri", {}).get(cle, {}).get("s")
		intai = P.postulIntai()
		manual = False
		if mem in P.VORBIRI or getattr(self.owner, "_hds_vorbire_manuala", None) == canal:
			# SPS2112A: asked for on this channel; the station's own text goes before it, unless the speech was chosen over it
			manual = P.numaiVorbirea(mem) or numaiVorbirea(self.owner)
			mem = P.VORBIRE
		elif not intai and not mem and P.cheieCanal(ref):
			manual = True
		ascuns = not proba and mem != P.VORBIRE and P.ascunsaPentruVoce(mem)
		if not proba and mem != P.VORBIRE and P.faraSubtitrariNiciodata() and not ascuns:
			self.opreste()
			self.motiv = "oprit"
			return
		if self.anulat and self.anulat != canal:
			self.anulat = None		# a channel left alone is tried again after a zap away and back
		if not proba and mem == P.OPRIT and not ascuns:
			# turned off by hand on this channel: speech does not listen here, so there is no sound to miss
			self.opreste()
			self.motiv = "oprit"
			return
		if not proba and self.anulat == canal and not ascuns:
			self.opreste()
			c = getattr(self, "sunet_cauza", None)
			self.motiv = "sunet" if c and c[0] == canal else "oprit"
			return
		epoch = None
		adapter = demux = None
		ts = False
		dvb = None
		captura_fara_api = False
		hisi = False
		intarziat = self.intarziat()
		if canal.startswith("1:") and intarziat is None:
			try:
				from enigma import iServiceInformation
				hisi = V.placaHisilicon()
				captura_fara_api = not hisi and not any(hasattr(iServiceInformation, name) for name in
					("sHdsSpeechDvb", "sHdsSpeechAudio", "sHdsSpeechCapture"))
				cod = getattr(iServiceInformation, "sHdsSpeechDvb", None) if (not hisi or
					hasattr(iServiceInformation, "sHdsSpeechCapture")) else None
			except ImportError:
				cod = None
			d = service.info().getInfoObject(cod) if cod is not None else None
			if (isinstance(d, dict) and
				all(type(d.get(k)) is int and d[k] >= 0 for k in ("adapter", "demux", "salt")) and
				d.get("ts") in (0, 1)):
				dvb = d
				adapter, demux, epoch, ts = d["adapter"], d["demux"], d["salt"], bool(d["ts"])
			# Without a playback mapping retain the passive SDK/native-copy path.
			# It never opens a guessed device, and may report missing audio.
		# The playback snapshot already includes its generation. A separate
		# observation can still describe the source before the loop started.
		if intarziat is not None:
			# IAT2112A: the decoder went over to the buffer of the same channel: nothing was lost, the listening goes on
			epoch = self.native_epoch = self.epoch = ("intarziat", intarziat.epoca)
			self.dvb_avea_marcaj = False
		elif dvb is None:
			self.actualizeazaSalt(service)
		else:
			self.urmarire_salt = epoch
		if epoch != getattr(self, "native_epoch", epoch):
			self.invalideazaNativa()
			self.opreste(pastreaza_proba=proba)
			self.epoch = epoch
			if dvb is not None:
				# A failed read on the previous route must not delay a newly ready loop.
				self.esec = None
		self.native_epoch = epoch
		if dvb is None and getattr(self, "dvb_avea_marcaj", False):
			# the playback mapping went away (a zap, timeshift): waiting for the new one is not a missing sound
			self.motiv = "ascult"
			self.dvb_avea_marcaj = False
			return
		self.dvb_avea_marcaj = dvb is not None
		tinta = V._traducere().limbaMeniului() if s.limba.value == "meniu" else s.limba.value
		if not proba and not manual:
			if getattr(self, "canal_prioritate", None) != canal:
				self.invalideazaNativa()
				self.canal_prioritate = canal
				self.esec = None		# the failures of another visit do not count here
				self.text_post = ""
				self.piste_post, self.piste_la = [], 0.0
				self.ultima_auto = None		# a track put here on another channel is not ours on this one
				self.origine_nativa = (canal, self.owner.subtitles_enabled, getattr(self.owner, "selected_subtitle", None))
			self.nativ_ok = True
			self.cfg_nativa = cfg
			acum = time.monotonic()
			curenta = getattr(self.owner, "selected_subtitle", None) if self.owner.subtitles_enabled else None
			# Hold saved choices even before their page is listed. Never filter
			# or replace a selection made by the user or the web UI; one made by the receiver at the zap is only the first try.
			tinuta = bool(mem and mem != P.VORBIRE and not ascuns) or bool(curenta and
				not P.aceeasiSubtitrare(curenta, getattr(self, "ultima_auto", None)) and not P.pusaSingura(self.owner, ref))
			avans = sys.modules.get("Components.HdsFilmAvans")
			if not tinuta and avans is not None and curenta and avans.tine(curenta, tinta):
				tinuta = True		# AVA2112A: a film in the language of the user keeps its subtitle through a quiet minute
			voce = P.vocea() is not None
			if voce and not tinuta and self._audioInTinta(service, canal, tinta):
				# the sound is in the language of the person: nothing to read over it
				if self.ultima_auto:
					self.restauraNativa()
				self.opreste()
				self.nativ_ok = True
				self.motiv = "tinta"
				return
			piste = []
			if not tinuta or curenta is None:
				if acum >= self.piste_la:
					from Components import HdsSubtitrareLipsa
					self.piste_la = acum + 1.0
					self.piste_post = [p["tuplu"] for p in P.subtitrari(service, doar_tupluri=True)
						if p.get("tuplu") and HdsSubtitrareLipsa.disponibilaAutomat(p["tuplu"], canal)]
				piste = self.piste_post
			# Keep the normal grace period while OCR availability is still loading.
			asteapta = bool(piste) or curenta is not None
			if tinuta:
				piste = []
			elif piste and (voce or (cle not in cfg.get("canale_oprite", ()) and P.limbaTraducerii())):
				piste = self.pisteRotatie(piste, acum)
			vorbire = self.prioritate.prefera(acum, asteapta)
			if vorbire and avans is not None and avans.cunoscute():
				# AVA2112A: the subtitle on the screen has all its lines: a quiet minute of the film is not a missing subtitle
				vorbire = False
			elif not vorbire and avans is not None and avans.esuata(curenta):
				vorbire = True		# its lines could not be brought: not waited for
			if ascuns:
				vorbire = False		# turned off here by the person: the voice reads the station's text, nothing is recognised
			if not vorbire:
				self.jurnalAsteapta(canal, "a subtitle (%d tracks, %s on, held %s, text %s)" % (len(piste),
					tuple(curenta) if curenta else "none", tinuta,
					"never" if self.prioritate.ultima is None else "%d s ago" % (acum - self.prioritate.ultima)))
				self.opresteAvans(True)
				self.opreste()
				self.nativ_ok = self.post_activ = True
				self.motiv = "traducere" if getattr(self, "nativ_esec", False) else "oprit" if ascuns and not self.prioritate.areText(acum) else "post"
			else:
				self.post_activ = False
			# The station is searched for its text also while the speech is recognised: that stops when the text comes (pagina).
			if piste:
				if not canal.startswith("4097:"):
					sunet = P.limbaCanonica(self.limbaPistei(service, canal)) or None
					dorita = P.limbaCanonica(tinta)
					piste = Cautare.ordinea(piste, dorita, sunet, self.limbaPiste)
					pista = self.cautare.alege(acum, piste, curenta, self.prioritate.ultima, lambda p: self.limbaPiste(p) == dorita)
				else:
					# AVA2112A (.107, a film with English and Romanian inside: the first one was put): the user's language first
					from Components import HdsFilmAvans
					noi = [p for p in piste if p[:4] not in self.cautare.incercate or curenta and p[:4] == curenta[:4]]
					if len(noi) > 1:
						noi = HdsFilmAvans.ordinea(noi, tinta, self.limbaPistei(service, canal))
					pista = self.cautare.alege(acum, noi, curenta, self.prioritate.ultima)
				if pista:
					V._jurnal("the station's subtitle is tried: %s on %s" % (tuple(pista), canal[:80]))
					puneNativa(self.owner, pista)
					self.ultima_auto = pista
			if not vorbire:
				return
			# Preserve native subtitles, explicit same-language captions and the web test.
			if (cfg.get("unde", "internet") in ("internet", "automat") and cfg.get("limba_audio", "pista") == "pista"
					and self._audioInTinta(service, canal, tinta)):
				if self.lucrator or self.cititor:
					self.opreste()
				self.nativ_ok = True
				self.motiv = "tinta"
				return
		if not proba and self._inAvans(service, ref, canal, cfg, tinta):
			if self.motiv == "cota":
				self.mesajCota()
			return
		local = self.limbaPeReceptor(cfg, service, canal)
		if not proba and not local and V.pauzaCota():
			# VRB0712A: the service said "quota" PRAG_COTA times in a row: no demux filter and nothing sent until the
			# pause ends (or a settings or key change); told once on the TV, without a question
			if self.lucrator or self.cititor:
				self.opreste()
			self.nativ_ok = True
			self.motiv = "cota"
			self.mesajCota()
			return
		if getattr(self, "banuiala", None) and self.verificaBanuiala(service, canal):
			return
		if captura_fara_api:
			# Native subtitles keep their priority above. Only an ASR capture with
			# no possible source is refused; unknown/legacy APIs and the SDK remain.
			self.opreste()
			self.nativ_ok = not manual
			self.motiv = "sunet"
			self.puneCauza(canal, "")
			self.jurnalSunet(canal, "native speech capture API unavailable; waiting for the matching enigma2 package")
			return
		# Keep the selected track and playback device in the same snapshot.
		# Older mappings lack pid and still need the service lookup.
		pid = dvb["pid"] if dvb is not None and "pid" in dvb else RD.pid_audio(service)
		if intarziat is not None and not 0 < pid < 0x1FFF:
			pid = intarziat.pid		# the same, while the picture waits
		if dvb is not None and not hisi:
			online = "dvb" if type(pid) is int and 0 < pid < 0x1FFF else None
		elif canal.startswith("1:"):
			online = "dvb"
		else:
			demux = RD.demux_serviciu(service)
			online = caleAudio(canal, ref.getPath(), pid, demux)
		cfg = dict(cfg)
		if cfg.get("unde") == "casa" and cfg.get("limba_audio") == "pista":
			cfg["limba_audio"] = self.limbaPistei(service, canal)
		from Components import HdsFraze
		cfg["propozitii"] = HdsFraze.pornite()
		ales = cfg.get("unde", "internet")
		if ales in ("receptor", "automat"):
			# PRP2112A: the receiver when it knows the language and its model is in memory, else the internet meanwhile;
			# the change starts the reader again by itself (cfg["unde"] is in `nou`)
			cfg["unde"] = "receptor" if local else "internet"
			if local:
				cfg.update(limba_audio=local, propozitii=True)
		dub = sys.modules.get("Components.HdsDublaj")
		dublaj = bool(dub is not None and dub.activ())
		if not proba and cfg["propozitii"] and online == "dvb":
			# IAT2112A: the channel plays a few seconds behind, so that the text and the voice come together with the picture
			from Components import HdsImagineIntarziata as I
			stare = I.pentru(self.owner).cere(canal, "receptor" if cfg.get("unde") == "receptor" else "vorbire", pid)
			if (stare != "") != (intarziat is not None):
				if intarziat is None and (self.lucrator or self.cititor):
					self.opreste()
				self.motiv = "ascult"
				return		# it begins, or it ended: the next step takes the right source
			if stare == "asteapta":
				self.motiv = "ascult"
				return		# the buffer has started, the channel is not on it yet
			if not stare and nav.getRecordings():
				self.suspenda()
				return
		nou = (canal, pid, demux, s.serviciu.value, tinta, cfg["recunoastere"], cfg["traducere"], cfg.get("unde"), cfg.get("limba_audio"), adapter, epoch, ts,
			cfg["propozitii"], dublaj)
		esec = getattr(self, "esec", None)
		if self.semn != nou and not proba and esec and esec[0] == canal and time.monotonic() < esec[2]:
			self.motiv = "sunet"
			return
		if self.semn != nou:
			self.opreste(pastreaza_proba=proba)
			self.nativ_ok = not proba
			# Reap asynchronously, never join a network worker on the main thread.
			_vechi[:] = [(w, c) for w, c in _vechi if w.fir.is_alive() or (c and c.fir.is_alive())]
			if _tap_inchideri:
				curataTap()
			if _vechi or (_activ is not None and _activ is not self):
				return
			if cfg.get("unde", "internet") == "internet" and not any(c.get("cheie") for c in cfg["recunoastere"]):
				if ales in ("automat", "receptor") and self._modelulVine():
					self.motiv = "ascult"		# no key is needed on this channel, the receiver is getting ready
					return
				self.motiv = "cheie"
				if not proba:
					self.lipsa = canal
				return
			# For DVB use only the service demux, with a separately opened PES filter.
			# No guessing of demux0: it might belong to a recording or another channel.
			if online is None:
				# right after a zap the PMT (pid, demux) is not there yet: missing sound and logged only when it lasts
				self.motiv = "ascult"
				fara = getattr(self, "fara_cale", None)
				if not fara or fara[0] != canal:
					self.fara_cale = (canal, time.monotonic())
				elif time.monotonic() - fara[1] > 5:
					self.motiv = "sunet"
					self.puneCauza(canal, "")
					self.jurnalSunet(canal, "no audio path: pid=%s demux=%s path=%s" % (pid, demux, ref.getPath()[:60]))
				return
			self.lucrator = V.Lucrator(cfg)
			self.lucrator.epoca_audio = (canal, pid, epoch, getattr(self, "urmarire_salt", None))
			self.lucrator.fir.start()
			if intarziat is not None:
				self.cititor = V.Cititor(intarziat.sursa(pid), self.lucrator, ts_permis=True)
				self.cititor.fir.start()
			elif online == "dvb":
				if dvb is not None and not V.placaHisilicon():
					self.cititor = V.Cititor(sursaDvb(pid, adapter, demux, ts), self.lucrator)
				else:
					from Components import HdsVorbireSunet
					self.cititor = HdsVorbireSunet.Cititor(self.lucrator, pcm=V.placaHisilicon(),
						flux_factory=fluxLocal(canal, pid, self.lucrator), dublaj=dublaj)
				self.tap_info = service.info()
				self.cititor.fir.start()
			elif (canal in _fara_copie or canal.split(":", 1)[0] in PLAYERE_EXTERNE) and V.placaHisilicon():
				# PRP2112A: the player gives no copy of this sound (DTS before the tap of hdsvorbire.h knew it, the external
				# players of ServiceApp): the mix of the receiver, silent while our own voice is heard
				from Components import HdsVorbireSunet
				self.cititor = HdsVorbireSunet.Cititor(self.lucrator, pcm=True, dublaj=dublaj)
				self.tap_info = service.info()
				self.cititor.fir.start()
			else:
				self.cititor = V.CititorPlayer(self.lucrator)
				self.cititor.fir.start()
				self.tap_info = service.info()
				self.tap_stat = {"apeluri": 0, "goale": 0, "octeti": 0, "fel": ""}
				self.cadre = True
			self.semn = nou
			self.pornit_la = time.monotonic()
			if not proba:
				self.doar_proba = False
			self.bifat = None
			self.motiv = "ascult"
			_activ = self
			self.epoch = epoch
		if epoch != getattr(self, "epoch", epoch):
			self.lucrator.goleste()
			self.sterge(vocea=True)
			self.prioritate = Prioritate()
			self.epoch = epoch
		if not proba:
			self.nativ_ok = not manual
		if self.cititor and hasattr(self.cititor, "feed") and self.tap_info is not None:
			self.cititor.feed(self.tap_info, pes_permis="PES-alt" not in _filtre_oprite)
		if self.cititor and not self.cititor.motiv:
			for nume, fir in (("recognition", self.lucrator.fir), ("audio", self.cititor.fir)):
				if getattr(fir, "ident", None) is not None and not fir.is_alive():
					self.cititor.motiv = "sunet"
					self.cititor.detaliu = "%s worker stopped; retrying" % nume
					break
		if (self.cititor and not self.cititor.motiv and
				time.monotonic() - (getattr(self.cititor, "ultim_cadru", 0.0) or 0.0) < 2.0):
			self.sunet_cauza = None		# sound reaches the reader on this channel: no reason left to tell
		if self.cititor and self.cititor.motiv:
			detaliu = getattr(self.cititor, "detaliu", "") or self.cititor.motiv
			if isinstance(self.cititor, V.CititorPlayer) and getattr(self, "tap_stat", None):
				if self.tap_stat["apeluri"] > 20 and not self.cititor.ferestre and (canal in _putin or not self.tap_stat["octeti"] and
						not self.tap_stat["fel"]):
					if len(_fara_copie) > 64:
						_fara_copie.clear()
					_fara_copie.add(canal)
				if self.tap_stat["octeti"] and not self.cititor.ferestre:
					_putin.add(canal)		# sound comes but not enough for one window (a live stream in bursts): twice, then the mix
				detaliu += "; tap %(apeluri)d reads, %(goale)d empty, %(octeti)d bytes, codec %(fel)s" % self.tap_stat
			self.puneCauza(canal, self.cauzaCititor(self.cititor))
			self.jurnalSunet(canal, detaliu)
			self.bifat = self.semn
			self.opreste()
			n = esec[1] + 1 if esec and esec[0] == canal else 1
			if not proba:
				pauza = PAUZE_REINCERCARE[n - 1] if n <= len(PAUZE_REINCERCARE) else PAUZA_RECUPERARE
				self.esec = (canal, min(n, len(PAUZE_REINCERCARE) + 1), time.monotonic() + pauza)
			else:
				self.anulat = canal
			self.motiv = "sunet"
			return
		if intarziat is None and (isinstance(self.cititor, V.Cititor) or hasattr(self.cititor, "stage")) and self.pazaSunet(service, canal):
			return
		if self.cadre is not None:
			self.dinPlayer(service)
		while self.lucrator is not None:
			try:
				rez = self.lucrator.iesire.get_nowait()
				if len(rez) >= 4 and rez[3] != self.lucrator.versiune:
					continue
			except queue.Empty:
				break
			self.audio_asteapta = (getattr(self, "audio_asteapta", []) + [rez])[-(BRUTE_ASTEAPTA if getattr(self.lucrator, "fraze", False) else 2):]
		if (getattr(self, "interval_afisat", None) and self.lucrator and
			self.interval_afisat["versiune"] != self.lucrator.versiune):
			self.sterge()
		asteapta, self.audio_asteapta = getattr(self, "audio_asteapta", []), []
		for rez in asteapta:
			text, delay, serv = rez[:3]
			interval = getattr(rez, "interval", None)
			verdict = self.verificaAudio(interval, service)
			if verdict == "asteapta":
				self.audio_asteapta.append(rez)
				continue
			if verdict == "vechi":
				continue
			self.esec = None		# sound reached the recogniser: later failures start counting again
			self.sunet_cauza = None
			if interval and interval.get("brut") and (text or serv == "liniste") and not proba:
				# PRP2112A: the words as spoken; HdsFraze makes the sentences, translates and shows them
				self.motiv = "ascult"
				self.intarziere = time.monotonic() - interval["inceput"]
				if serv not in ("receptor", "liniste") and interval.get("limba"):
					auzita = getattr(self, "limba_auzita", None)
					self.limba_auzita = (canal, interval["limba"], auzita[2] + 1 if auzita and auzita[:2] == (canal, interval["limba"]) else 1)
				f = self._fraze(True)
				rest = (interval.get("limba", ""), cfg["traducere"], cfg["tinta"], canal, interval.get("sigur", True), interval.get("pauza", False))
				from Components import HdsFraze
				taie = HdsFraze.TAIE_FLUX_S if interval.get("flux") else HdsFraze.TAIE_S
				if interval.get("ceas_film"):
					f.sunet(text, interval["pts_inceput"] / 90000.0, interval["pts_sfarsit"] / 90000.0, *rest,
						film=intarziat.ceasul if interval.get("intarziat") and intarziat is not None else self.ceasFilm(), taie_la=taie)
				else:
					f.sunet(text, interval["inceput"], interval["sfarsit"], *rest, taie_la=taie)
				continue
			if text:
				if proba:
					_proba.update(text=text, lucreaza=False)
					self.proba_pana = 0
					if self.doar_proba:
						self.opreste()
						return
				if interval and getattr(text, "replici", ()) and interval["ceas_afisare"] != "monoton":
					text = self.repliciLaRedare(rez)
				original = serv == "traducere"
				self.afiseaza(text, interval["intarziere"] if interval else delay, citeste=not original)
				if interval:
					self.interval_afisat = dict(interval, afisare=time.monotonic())
					self.expira = min(self.expira, interval["inceput"] + interval.get("max_varsta", V.MAX_VARSTA))
				# TRS1912A: untranslated text shown (all translation services failed): one notice per episode
				self.traducere_original = original
				if original:
					self.motiv = "traducere"
				else:
					self.traducere_spusa_episod = False
			elif serv in ("serviciu", "model", "cota", "traducere"):
				# A failed next window must not cut short the last valid subtitle.
				if serv in ("model", "cota"):
					self.sterge()
				self.motiv = serv
			elif serv in V.SERVICII or serv in ("casa", "receptor"):
				# A successful silent window also ends a transient service warning.
				self.motiv = "ascult"
		if self.text and time.monotonic() >= self.expira:
			self.sterge()

	def limbaPistei(self, service, canal):
		"""the language of the sound track heard now, two letters; "" when the channel does not say"""
		from Components import HdsRadioDate as RD
		i = getattr(getattr(self, "owner", None), "hdsIntarziere", None)
		if i is not None and i.stare == "aduna" and getattr(self, "limba_audio", ""):
			return self.limba_audio		# IAT2112A: the picture waits, the buffer has given no table of the channel yet
		pid, acum = RD.pid_audio(service), time.monotonic()
		semn = (canal, pid, self.versiune_cfg)
		nou = getattr(self, "semn_limba_audio", None) != semn
		if nou or acum >= self.limba_audio_la:
			# read again: right after a zap the track is there before its language
			self.semn_limba_audio, self.limba_audio_la = semn, acum + 1.0
			from Components import HdsPisteLimbi as P
			limba = ""
			try:
				piste, i = P.pisteAudio(service)
				pista = next((x for x in piste if x["pid"] == pid), None) or (piste[i] if 0 <= i < len(piste) else None)
				limbi = pista["limbi"] if pista else []
				if pista and not limbi:
					# many channels name the track in the programme data ("Stereo", "Dolby Digital 2.0") and the driver gives
					# that name instead of the language (ZDF HD): the language is next to it, in the same data
					from Components.Converter.HdsCommon import componente_sunet
					limbi = [P.limbaCanonica(iso) for iso, text in componente_sunet(service.info()) if text and text.startswith(pista["text"])]
				limba = V._traducere().cod2(limbi[0]) if limbi and limbi[0] else ""
				auzita = getattr(self, "limba_auzita", None)
				if not limba and auzita and auzita[0] == canal and auzita[2] >= 2:
					limba = auzita[1]		# the channel does not say, the service on the internet heard it
			except Exception as e:
				V._jurnal("the language of the sound is not known: %s %s" % (e.__class__.__name__, str(e)[:120]))
			if nou or limba:
				if limba != getattr(self, "limba_audio", None):
					V._jurnal("the sound of the channel is in %s" % (limba or "an unknown language"))
				self.limba_audio = limba
		return self.limba_audio

	@staticmethod
	def _modelulVine():
		from Components import HdsVorbireLocala as L
		s = L.stare()
		return s["motiv"] in ("lipsa", "pregateste") or s["motiv"] == "model" and not s["model"]

	def limbaPeReceptor(self, cfg, service, canal):
		"""PRP2112A: the language the receiver itself listens to on this channel now; "" = the internet"""
		if cfg.get("unde") not in ("receptor", "automat"):
			return ""
		limba = cfg.get("limba_audio") or "pista"
		if limba == "pista":
			limba = self.limbaPistei(service, canal)
		from Components import HdsVorbireLocala as L
		return limba if L.gata(limba) else ""

	def verificaBrut(self, interval, service):
		"""PRP2112A: the words of a long window (HdsFraze) are never thrown away for their clock. A film gives its sound
		9-19 s before it is heard (.102, 21.12, an HLS film from Emby): its words go on at once, with the place in the film
		where they are heard, and HdsFraze shows each sentence when the picture gets there."""
		w = self.lucrator
		if w is None or interval["versiune"] != w.versiune or interval["epoca"] != w.epoca_audio:
			return "vechi"
		if interval.get("pts_inceput") is None:
			return "bun"
		if interval.get("pts_domeniu") != "player":
			i = self.intarziat()
			t = i.secunda(interval["pts_inceput"]) if i is not None else None
			if t is not None:
				# IAT2112A: the place on the line of the late picture, whose clock shows the sentence
				interval["pts_sfarsit"] += int(t * 90000) - interval["pts_inceput"]
				interval["pts_inceput"] = int(t * 90000)
				interval["ceas_film"] = interval["intarziat"] = True
			return "bun"
		pozitie = pozitieFilm(service)
		if pozitie is None:
			return "bun"
		avans = interval["avans"] = interval["pts_sfarsit"] / 90000.0 - pozitie
		if interval.get("ordine", 0) <= 3 or not interval.get("ordine", 0) % 20:
			V._jurnal("film window %s: its sound is %.1f s ahead of the picture when its words are ready" % (
				interval.get("ordine"), avans))
		interval["ceas_film"] = -AVANS_MAX_S < avans < AVANS_MAX_S		# else the two clocks have another origin
		return "bun"

	def repliciLaRedare(self, rez):
		# A live response may already be late. Show all due lines in one update,
		# keeping only the future suffix in the same bounded queue slot.
		text, delay, serv, versiune = rez
		d = rez.interval
		replici = text.replici
		for i, (_, start) in enumerate(replici):
			if start <= d["intarziere"]:
				continue
			rest = tuple((t, s - start) for t, s in replici[i:])
			urmator = V.TextAudio(" ".join(t for t, _ in rest), replici=rest)
			interval = dict(d, inceput=d["inceput"] + start, pts_inceput=d["pts_inceput"] + round(start * 90000),
				parte=d.get("parte", 0) + i)
			self.audio_asteapta.append(V.RezultatAudio(urmator, delay, serv, versiune, interval))
			return " ".join(t for t, _ in replici[:i])
		return str(text)

	def verificaAudio(self, interval, service):
		if interval and interval.get("brut"):
			return self.verificaBrut(interval, service)
		if not interval:
			return "bun"  # legacy passive readers; no PTS synchronization claimed
		w = self.lucrator
		acum = time.monotonic()
		max_varsta = interval.get("max_varsta", V.MAX_VARSTA)
		if (w is None or interval["versiune"] != w.versiune or interval["epoca"] != w.epoca_audio or
			acum - interval["inceput"] > max_varsta or interval["sfarsit"] > acum + 0.1):
			return "vechi"
		precedent = getattr(self, "interval_afisat", None)
		if (precedent and precedent["epoca"] == interval["epoca"] and
			(precedent["ordine"], precedent.get("parte", 0)) >= (interval["ordine"], interval.get("parte", 0))):
			return "vechi"
		pts = interval.get("pts_inceput")
		interval["ceas_afisare"] = "monoton"
		interval["intarziere"] = max(0.0, acum - interval["inceput"])
		if pts is not None:
			player = interval.get("pts_domeniu") == "player"
			ceas = None if player else self.ceasuri(service)
			pozitie, modulo = (ceas[0], 1 << 31) if ceas and type(ceas[0]) is int and ceas[0] >= 0 else (None, 1 << 33)
			if player:
				try:
					seek = service.seek()
					err, poz = seek.getPlayPosition() if seek else (-1, -1)
					if err == 0 and type(poz) is int and poz >= 0:
						pozitie = poz
				except (AttributeError, TypeError, ValueError):
					pass
			if pozitie is not None:
				interval["ceas_afisare"] = "player" if player else "pes"
				diferenta = V.distantaPts(pozitie, pts, modulo)
				if diferenta < 0:
					return "asteapta"
				if diferenta > max_varsta:
					return "vechi"
				# A buffered stream can reach the decoder long after capture.
				interval["intarziere"] = max(0.0, diferenta)
		return "bun"

	def ceasFilm(self):
		"""the clock of the film: the place in seconds, still during a pause"""
		if getattr(self, "_ceas_film", None) is None:
			nav, stare = self.owner.session.nav, [0.0, 0.0]

			def ceas():
				acum = time.monotonic()
				if acum - stare[0] > 0.05:
					stare[0] = acum
					p = pozitieFilm(nav.getCurrentService())
					if p is not None:
						stare[1] = p
				return stare[1]
			self._ceas_film = ceas
		return self._ceas_film

	inghite = False

	def postulAreText(self):
		"""the subtitle of the station gives text on this channel"""
		ref = self.owner.session.nav.getCurrentlyPlayingServiceReference()
		return bool(ref and self.canal_prioritate == ref.toString() and self.prioritate.areText(time.monotonic()))

	def limbaPiste(self, pista):
		from Components import HdsPisteLimbi as P
		return (P.limbaCanonica(pista[4]) if len(pista) > 4 and pista[4] else None) or None

	def jurnalAsteapta(self, canal, motiv):
		"""PRP2112A: why speech does not listen, once for each channel and kind of reason"""
		semn = (canal, motiv.split("(", 1)[0])
		if getattr(self, "asteapta_spus", None) != semn:
			self.asteapta_spus = semn
			V._jurnal("speech waits for %s: %s" % (motiv, str(canal)[:80]))

	def jurnalSunet(self, canal, detaliu):
		# One log line per channel and reason: why speech subtitles have no sound (support and model ports).
		if getattr(self, "spus_sunet", None) != (canal, detaliu):
			self.spus_sunet = (canal, detaliu)
			V._jurnal("no sound on %s: %s" % (canal, detaliu))

	def mesajTraducere(self):
		if self.motiv != "traducere":
			return
		if getattr(self, "traducere_original", False):
			# TRS1912A: the original is on screen; the reason is told once, until a translation succeeds again
			if getattr(self, "traducere_spusa_episod", False) or \
					getattr(self.owner.session, "current_dialog", self.owner) is not self.owner:
				return
			text = mesaj("traducere", detaliuTraducere(self), ascuns=False)
			self.traducere_spusa_episod = True
			if text:
				from Tools import Notifications
				from Screens.MessageBox import MessageBox
				Notifications.AddPopup(text, MessageBox.TYPE_INFO, 8, "HdsVorbireTraducere")
			return
		acum = time.monotonic()
		if acum < getattr(self, "traducere_mesaj_dupa", 0) or getattr(self.owner.session, "current_dialog", self.owner) is not self.owner:
			return
		self.traducere_mesaj_dupa = acum + 30
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(mesaj("traducere", detaliuTraducere(self)), MessageBox.TYPE_INFO, 8, "HdsVorbireTraducere")

	def puneCauza(self, canal, cauza):
		"""SUB1812A: the reason there is no sound on this channel; the time of the first failure here is kept"""
		c = getattr(self, "sunet_cauza", None)
		self.sunet_cauza = (canal, cauza or "", c[2] if c and c[0] == canal else time.monotonic())

	@staticmethod
	def cauzaCititor(c):
		cauza = getattr(c, "cauza", "") or getattr(getattr(c, "delegate", None), "cauza", "") or ""
		if not cauza and isinstance(c, V.CititorPlayer):
			cauza = "internet"
		if not cauza and getattr(c, "motiv", "") == "format":
			cauza = "format"
		return cauza

	def redaCanalul(self, canal):
		"""SUB1812A: True when the decoder's audio or picture clock moved on this channel within REDA_S, False when neither
		moved for REDA_S (a scrambled channel without a key, no signal: nothing plays), None while not known (a player
		without these clocks stays None)"""
		acum = time.monotonic()
		o = getattr(self, "ceas_canal", None)
		if o is None or o["canal"] != canal:
			o = self.ceas_canal = {"canal": canal, "a": None, "v": None, "mers_la": None, "de_la": acum, "la": -1.0}
		if acum - o["la"] >= 1.0:
			o["la"] = acum
			ceas = self.ceasuri(self.owner.session.nav.getCurrentService())
			for k, x in zip(("a", "v"), ceas or ()):
				if isinstance(x, int) and x > 0:
					_ceasuri_merg[0] = True
					if o[k] is not None and x != o[k]:
						o["mers_la"] = acum
					o[k] = x
		if o["mers_la"] is not None and acum - o["mers_la"] < REDA_S:
			return True
		if acum - o["de_la"] < REDA_S:
			return None
		if o["a"] is None and o["v"] is None and not (canal.startswith("1:") and _ceasuri_merg[0]):
			return None		# a player, or a driver that never gives these clocks: not known (told as before)
		return False

	def playerReda(self):
		"""False when the player has no position (the stream did not start or failed), None when it does not say"""
		try:
			eroare, pozitie = self.owner.session.nav.getCurrentService().seek().getPlayPosition()
			return not eroare and pozitie >= 0
		except Exception:
			return None

	def eFilm(self):
		"""a film or a recording has a length; a live stream has none"""
		try:
			seek = self.owner.session.nav.getCurrentService().seek()
			eroare, lungime = seek.getLength()
			return not eroare and lungime > 60 * 90000
		except Exception:
			return False

	def mesajSunet(self):
		ref = self.owner.session.nav.getCurrentlyPlayingServiceReference()
		cauza = getattr(self, "sunet_cauza", None)
		if ref is None or not cauza or cauza[0] != ref.toString():
			return		# no reason recorded on this channel: nothing to tell
		reda = self.redaCanalul(cauza[0])		# watched also between retries
		if getattr(self, "suspendat", False) or self.motiv != "sunet":
			return
		if getattr(self.owner.session, "current_dialog", self.owner) is not self.owner:
			return
		semn = (cauza[0], V._date.versiune)
		if getattr(self, "sunet_spus", None) == semn:
			return
		if time.monotonic() - cauza[2] < (MESAJ_SUNET_SIGUR_S if cauza[1] in CAUZE_SIGURE else MESAJ_SUNET_S):
			return
		if reda is False and cauza[1] != "paza":		# "paza": our filter stopped the sound, a radio has no picture clock
			if getattr(self, "tacere_spusa", None) != semn:
				self.tacere_spusa = semn
				V._jurnal("no sound message not shown on %s (%s): the channel plays nothing" % (cauza[0], cauza[1] or "general"))
			return
		if reda is None and (cauza[1] in ("criptat", "copie_criptata") or time.monotonic() - self.ceas_canal["de_la"] < REDA_S):
			return		# a scrambled channel is told only while it plays: not decrypted, the access screen says it already
		if not cauza[0].startswith("1:") and self.playerReda() is False:
			# PRP2112A (.129, 21.12 11:38, a film taken up again without its server): nothing plays, no sound to miss
			return
		self.sunet_spus = semn
		if not cauza[0].startswith("1:") and self.eFilm():
			# PRP2112A (Eduard 21.12, films): no window over a film; the log says why
			V._jurnal("no sound copy of the film (%s): not told on the screen" % (cauza[1] or "general"))
			return
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(mesaj("sunet", cauza=cauza[1]), MessageBox.TYPE_INFO, 10, "HdsVorbireSunet")
		V._jurnal("no sound message shown on %s: %s" % (cauza[0], cauza[1] or "general"))

	def mesajCota(self):
		# Also tell the viewer when a backup hides the daily limit; once for each quota period, also after a restart.
		acum = time.monotonic()
		if acum < _cota_aratata[0] or getattr(self.owner.session, "current_dialog", self.owner) is not self.owner:
			return
		p = V.pauzaCota()
		r = rezervaDeSpus(self)
		if r is not None:
			from Components import HdsCoteSpuse as S
			if S.prima("rezerva", r[1]):
				from Tools import Notifications
				from Screens.MessageBox import MessageBox
				_cota_aratata[0] = acum + 600
				Notifications.AddPopup(S.text(*r), MessageBox.TYPE_INFO, COTA_S, "HdsVorbireCota")
				return
		c = cotaDeSpus(self)
		if c is None:
			return
		serv, secunde, zilnic, alt = c
		_cota_aratata[0] = acum + min(secunde, 600)		# the file is not read ten times a second
		from Components import HdsCoteSpuse as S
		if not S.prima(serv, secunde if zilnic else S.panaLaMiezulNoptii()):
			return
		T = V._traducere()
		text = S.text(T.numeServiciu(serv), secunde, alt) if zilnic else textCota()
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(text, MessageBox.TYPE_INFO, COTA_S, "HdsVorbireCota")
		if p:
			V._jurnal("quota pause message shown: %s, %.0f min left" % (p[1], p[0] / 60.0))

	def ceasuri(self, service):
		"""(audio clock, picture clock) of the decoder, or None when the service gives no such information"""
		try:
			from enigma import iServiceInformation
			info = service.info()
			return (info.getInfo(iServiceInformation.sUser + INFO_PTS_SUNET),
				info.getInfo(iServiceInformation.sUser + INFO_PTS_VIDEO))
		except Exception:
			return None

	def pazaSunet(self, service, canal):
		"""VRB0712A, the sound guard (see PTS_PAS_S): True when the reader was closed because the sound of the decoder
		stopped while its demux filter was open (then verificaBanuiala decides)"""
		acum = time.monotonic()
		c = self.cititor
		if hasattr(c, "stage") and c.stage not in ("demux", "pes-nativ"):
			return False
		if getattr(c, "delegate", None) is not None:
			c = c.delegate
		p = getattr(self, "paza", None)
		if p is None or p["canal"] != canal or p["cititor"] is not c:
			p = self.paza = {"canal": canal, "cititor": c, "la": 0.0, "sunet": None, "mers_la": acum, "a_mers": False,
				"lipsa": 0, "video": None, "video_la": 0.0, "jurnal_la": acum + JURNAL_CITIRE_S[0], "citiri": 0,
				"schimbari": 0, "strain": 0, "dif": None}
		if acum < p["la"]:
			return False
		p["la"] = acum + PTS_PAS_S
		if acum >= p["jurnal_la"]:
			p["jurnal_la"] = acum + JURNAL_CITIRE_S[1]
			V._jurnal("speech reading %s: %s filter%s, %d KB, decoder audio clock moved in %d of %d reads%s%s" % (canal,
				getattr(c, "filtru", "") or "no", " on another demux" if getattr(c, "alt", False) else "",
				getattr(c, "octeti", 0) // 1024, p["schimbari"], p["citiri"],
				", PES clock %+.1f s from it" % p["dif"] if p["dif"] is not None else "",
				" (no audio clock from the driver)" if p["lipsa"] >= PTS_LIPSA_CITIRI and not p["schimbari"] else ""))
		ceas = self.ceasuri(service)
		if ceas is None:
			return False
		a, v = ceas
		p["citiri"] += 1
		if (isinstance(a, int) and a > 0) or (isinstance(v, int) and v > 0):
			_ceasuri_merg[0] = True
		pp = getattr(c, "pts_pes", None)
		ref = a if isinstance(a, int) and a > 0 else (v if isinstance(v, int) and v > 0 else None)
		if getattr(c, "alt", False) and pp is not None and ref is not None and \
				acum - getattr(c, "pts_pes_la", 0.0) < PTS_OPRIT_S:
			# another demux may be fed by another tuner: what it reads must be the stream the decoder plays (checked
			# against the audio clock, or the picture clock where the driver gives no audio clock: AC-3 on the H8)
			d = (pp - ref) % 0x80000000
			if d >= 0x40000000:
				d -= 0x80000000
			p["dif"] = d / 90000.0
			p["strain"] = p["strain"] + 1 if abs(p["dif"]) > ALT_FLUX_MAX_S else 0
			if p["strain"] >= 3 and not getattr(c, "motiv", ""):
				# the usual retry (PAUZE_REINCERCARE, then PAUZA_RECUPERARE) takes it from here, one log line
				c.detaliu = "the other demux carries another stream (PES clock %+.0f s from the decoder clock)" % p["dif"]
				c.motiv = "sunet"
				c.cauza = "alt_tuner"
				return False
		if not (isinstance(a, int) and a > 0):
			# no clock now: the count starts again when it comes back (and a driver that never gives one: no guard)
			p["sunet"], p["a_mers"] = None, False
			p["lipsa"] += 1
			if p["lipsa"] == PTS_LIPSA_CITIRI and not p["schimbari"]:
				V._jurnal("sound guard off on %s: the decoder gives no audio clock (%s)" % (canal, a))
			return False
		if a != p["sunet"]:
			if p["sunet"] is not None:
				p["a_mers"] = True
				p["schimbari"] += 1
			p["sunet"], p["mers_la"] = a, acum
		if isinstance(v, int) and v > 0 and v != p["video"]:
			p["video"], p["video_la"] = v, acum
		filtru = getattr(c, "filtru", "")
		if not p["a_mers"] or acum - p["mers_la"] < PTS_OPRIT_S or not filtru:
			return False
		if acum - getattr(c, "ultim_cadru", 0.0) >= PTS_CADRE_S:
			return False		# our reader takes no audio frames either: the stream stopped (signal), not our filter
		if self.mut():
			return False
		try:
			from enigma import iServiceInformation
			cod = getattr(iServiceInformation, "sHdsServiceAudio", None)
			if cod is not None and service.info().getInfo(cod) == 0:
				return False		# the sound is given to another program on purpose
		except Exception:
			pass
		fel = filtru + ("-alt" if getattr(c, "alt", False) else "")
		V._jurnal("decoder audio clock stopped %.1f s while the speech %s filter was open on %s (audio clock %d, %d KB "
			"read): reader closed, watching the clock %.0f s" % (acum - p["mers_la"], fel, canal, p["sunet"],
			getattr(c, "octeti", 0) // 1024, PTS_VERIFICARE_S))
		self.opreste()
		self.nativ_ok = True
		self.motiv = "sunet"
		self.banuiala = {"canal": canal, "fel": fel, "sunet": p["sunet"], "de": p["mers_la"], "pana": acum + PTS_VERIFICARE_S,
			"imagine": acum - p["video_la"] < PTS_OPRIT_S, "video": p["video"]}
		esec = getattr(self, "esec", None)
		n = esec[1] + 1 if esec and esec[0] == canal else 1
		self.esec = (canal, min(n, len(PAUZE_REINCERCARE) + 1), acum + PTS_VERIFICARE_S + PAUZE_REINCERCARE[0])
		return True

	def verificaBanuiala(self, service, canal):
		"""After the guard closed the reader: True while the audio clock is still watched (the step waits), False once
		decided. The clock moving again: not our filter. Still stopped after PTS_VERIFICARE_S with the picture going on
		(or a channel without picture): the filter took the sound; channel left alone, filter kind off for the session."""
		b = self.banuiala
		acum = time.monotonic()
		if b["canal"] != canal:
			self.banuiala = None		# a zap starts the decoder again; nothing proven
			return False
		ceas = self.ceasuri(service)
		a, v = ceas if ceas else (-2, -2)
		if isinstance(a, int) and a > 0 and a != b["sunet"]:
			self.banuiala = None
			V._jurnal("decoder audio clock moved again %.1f s after the speech %s filter closed on %s: not that filter" % (
				acum - (b["pana"] - PTS_VERIFICARE_S), b["fel"], canal))
			return False
		if b["imagine"] and isinstance(v, int) and v > 0 and v != b["video"]:
			b["video_mers"] = True
			b["video"] = v
		if acum < b["pana"]:
			self.motiv = "sunet"
			return True
		self.banuiala = None
		if b["imagine"] and not b.get("video_mers"):
			V._jurnal("decoder audio and picture clocks both stopped on %s: the signal, not the speech filter" % canal)
			return False
		_filtre_oprite.add(b["fel"])
		self.anulat = canal
		self.motiv = "sunet"
		self.puneCauza(canal, "paza")
		V._jurnal("decoder sound stopped while the speech %s filter was open on %s and stayed stopped %.0f s after it "
			"closed (audio clock %d): channel left alone, no %s filter until the interface restarts" % (b["fel"], canal,
			acum - b["de"], b["sunet"], b["fel"]))
		return True

	def mut(self):
		try:
			from enigma import eDVBVolumecontrol
			return bool(eDVBVolumecontrol.getInstance().isMuted())
		except Exception:
			return False

	def invalideazaNativa(self):
		self.epoca_nativa = getattr(self, "epoca_nativa", 0) + 1
		self.nativ_esec = False
		self.traducere_detaliu = {}
		self.traducere_mesaj_dupa = 0
		self.text_post = ""
		self.expira_post = 0
		self.post_activ = False
		self.prioritate = Prioritate()
		self.cautare = Cautare()
		self.lista_ocr = self.citibile_ocr = self.fara_ocr = None
		# Keep bounded old bindings: late translations must be refused by the widget too.

	def actualizeazaSalt(self, service):
		if self.intarziat() is not None:
			return		# IAT2112A: another decoder on the same channel is not a jump
		try:
			from enigma import iServiceInformation
			cod = getattr(iServiceInformation, "sHdsSpeechEpoch", None)
			epoch = service.info().getInfoObject(cod) if cod is not None else None
		except Exception:
			return
		if not isinstance(epoch, int):
			return
		if epoch != getattr(self, "urmarire_salt", epoch):
			self.invalideazaNativa()
			self.opreste(pastreaza_proba=True)
		self.urmarire_salt = epoch

	def dinPlayer(self, service):
		# getInfoObject copies a native mailbox; no Python thread touches GstBuffer.
		from enigma import iServiceInformation
		from Components.HdsCopieSunet import citeste
		cod = getattr(iServiceInformation, "sHdsSpeechAudio", None)
		if cod is None:
			self.anulat = self.semn[0]
			self.opreste()
			self.motiv = "nucleu"
			return
		d = citeste(self.tap_info, cod, self.cititor)
		st = getattr(self, "tap_stat", None)
		if st is not None:
			st["apeluri"] += 1
			if isinstance(d, dict) and d:
				st["octeti"] += len(d.get("date") or b"")
				st["fel"] = d.get("fel") or st["fel"]
			else:
				st["goale"] += 1
		if isinstance(d, dict):
			if d.get("salt") and not getattr(self.lucrator, "fraze", False):
				self.invalideazaNativa()
				self.sterge(vocea=True)
				self.lucrator.goleste()
				self.prioritate = Prioritate()
				self.text_post = ""
				while not self.cititor.intrare.empty():
					try:
						self.cititor.intrare.get_nowait()
					except queue.Empty:
						break
			if d.get("date") or d.get("salt"):
				d["versiune"] = self.lucrator.versiune
				V.puneUltima(self.cititor.intrare, d)

	def arata(self, text):
		# The window and the widget visible first (above the service's own subtitle widget), then the text.
		from enigma import eSubtitleWidget, ePoint, eSize
		self.aratat = True
		window = self.owner.subtitle_window
		if self.widget is None:
			self.widget = eSubtitleWidget(window.instance)
			self.widget.move(ePoint(0, 0))
			self.widget.resize(eSize(window.instance.size().width(), window.instance.size().height()))
			self.widget.setZPosition(1)
		window.show()
		# measured on ZGEMMA H8.2H Plus: the window may say shown while its instance is hidden (isVisible 0)
		if not window.instance.isVisible():
			window.instance.show()
		self.widget.show()
		getattr(self.widget, "showSpoken", self.widget.showSample)(text)

	def afiseaza(self, text, delay, citeste=True):
		self.text, self.intarziere = text, delay
		self.expira = time.monotonic() + min(8, max(3.2, len(text) / 20.0))
		import sys
		dub = sys.modules.get("Components.HdsDublaj")
		# TRS1912A: text left untranslated (all translation services failed) is shown but not read by the dubbing
		if dub and dub.activ() and citeste:
			dub.pagina([text])
			if dub.ascuns():
				if self.widget is not None:
					self.widget.hide()
				self.motiv = "ascult"
				return
		self.arata(text + ("\n~%.0f s" % delay if time.monotonic() - self.pornit_la < 8 else ""))
		self.motiv = "ascult"
