# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Service access and display live exclusively on the main loop.
import queue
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
LIPSA_DIN_NOU_S = 600.0	# and again after this long while the key is still missing (or after speech is turned on again)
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
_cota_aratata = [0.0]	# the end of the quota pause already told on the TV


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
			ecou = any(V._traducere().normalizeaza(a).casefold() == V._traducere().normalizeaza(b).casefold()
				and any(c.isalpha() for c in a) for a, b in zip(originale, texte))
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
 return [mesaj("traducere", detaliu)] + [""] * (max(1, count) - 1)


def incearca():
	from Components import HdsPisteLimbi as P
	p = P.infobarActiv()
	v = getattr(p, "hdsVorbire", None)
	if v is None:
		return False
	_proba.update(text="", lucreaza=True, pana=time.monotonic() + 30)
	v.proba_pana = time.monotonic() + 15
	v.doar_proba = v.lucrator is None
	v.trezeste()
	v.pasSigur()
	return True


def activ():
	return _activ


def alege(infobar):
	from Components import HdsPisteLimbi as P
	ref = infobar.session.nav.getCurrentlyPlayingServiceReference()
	if ref is None or not V.salveaza({}, canal=cheie(ref, V._date.copie or {})):
		return False
	v = getattr(infobar, "hdsVorbire", None)
	infobar._hds_vorbire_manuala = ref.toString() if ref else None
	infobar._hds_vorbire_automata = None
	puneNativa(infobar, None)
	if v:
		v.bifat = None
		v.anulat = v.esec = None
		v.invalideazaNativa()
		v.trezeste()
	return True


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
	clocks = None
	if owner is not None and hasattr(v, "ceasuri"):
		clocks = v.ceasuri(owner.session.nav.getCurrentService())
	return dict({"result": True, "pornit": s.pornit.value, "serviciu": s.serviciu.value, "limba": s.limba.value,
		"recunoastere": s.recunoastere.value, "limba_vorbirii": s.limba_vorbirii.value,
		"local": C.stare() if s.recunoastere.value == "casa" else L.stare(),
		"mesaj_local": C.mesaj() if s.recunoastere.value == "casa" else L.mesaj() if s.recunoastere.value == "receptor" else "",
		"automat": bool(v and getattr(owner, "_hds_vorbire_automata", None) and
			getattr(owner, "_hds_vorbire_automata", None) == v.canal_prioritate and not getattr(v, "suspendat", False)),
		"text": textCurent(v), "motiv": v.motiv if v else "oprit",
		"sunet_sursa": getattr(reader, "filtru", ""),
		"sunet_octeti": getattr(reader, "octeti", 0),
		"sunet_ceasuri": clocks,
		"traducere": detaliuTraducere(v),
		"intarziere": round(v.intarziere, 1) if v else 0,
		"indiciu": bool(v and v.lucrator and time.monotonic() - v.pornit_la < 8),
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
		return self.filtru.adauga(self.sursa.citeste(ms))

	def inchide(self):
		self.sursa.inchide()
		self.filtru = None


class Prioritate(object):
	TACERE = 20.0
	def __init__(self):
		self.inceput = None
		self.ultima = None

	def pagina(self, texte, acum):
		if any(isinstance(t, str) and t.strip() for t in texte):
			self.ultima = acum
			return True
		return False

	def prefera(self, acum, piste):
		if self.inceput is None:
			self.inceput = acum
		if self.ultima is not None and acum - self.ultima < self.TACERE:
			return False
		return not piste or acum - self.inceput >= self.TACERE


def nativa():
	from Components import HdsPisteLimbi as P
	v = getattr(P.infobarActiv(), "hdsVorbire", None)
	if v and getattr(v.owner, "_hds_vorbire_manuala", None) == v.canal_prioritate:
		return None
	if v and getattr(v, "nativ_ok", False) and (V.initConfig().pornit.value or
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
	if v and v.prioritate.pagina(texte, time.monotonic()):
		v.opreste()
		v.nativ_ok = v.post_activ = True
		v.motiv = "post"
	return v


def textCota():
	"""VRB0712A: speech paused by itself after repeated quota answers: which service said so and until when (only
	strings already translated); "" when there is no pause"""
	p = V.pauzaCota()
	if not p:
		return ""
	T = V._traducere()
	ora = time.strftime("%H:%M", time.localtime(time.time() + p[0]))
	pana = _t("cota terminată până la %s") % ora
	return "%s: %s\n%s" % (_t("Subtitrări din vorbire"), T.textEroare(T.E_COTA, p[1]), pana[:1].upper() + pana[1:])


def detaliuTraducere(v):
	worker = getattr(v, "lucrator", None)
	translator = getattr(getattr(worker, "motor", None), "tr", None)
	return dict(getattr(translator, "eroare_integrala", {}) or getattr(v, "traducere_detaliu", {}) or {})


def mesaj(motiv, detaliu=None):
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
	return {"ascult": _t("Ascult sunetul canalului."), "cheie": _t("Pune întâi cheia: deschide configurarea de mai jos."),
		"post": _t("Subtitrarea postului are prioritate."),
		"sunet": _t("Nu primesc sunetul canalului pentru subtitrări. Reîncerc singur. Poți încerca alt canal sau verifica Setări > Sunet și subtitrări."),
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
		self.pista_la = 0
		self.index_pista = 0
		self.origine_nativa = None
		self.ultima_auto = None
		self.pcm = bytearray()
		self.cadre = None
		self.lipsa = None
		self.lipsa_dupa = 0
		self.timer = eTimer()
		self.timer.callback.append(self.pasSigur)
		from Components.config import config
		config.misc.standbyCounter.addNotifier(self.opreste, initial_call=False)
		infobar.onClose.append(self.inchide)
		infobar.session.nav.record_event.append(self.laInregistrare)
		s = V.initConfig()
		if s.pornit.value:
			V._traducere().puneLegatura()
		self.pas_ms = PAS_MS if s.pornit.value else 0
		try:
			s.pornit.addNotifier(self.laPornire, initial_call=False)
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
		if element.value:
			V._traducere().puneLegatura()
			self.trezeste()
		else:
			self.restauraNativa()
			self.suspenda()
			self.timer.stop()
			self.pas_ms = 0

	def rar(self):
		"""Oprit: nicio citire periodica; notifierul sau proba il trezeste."""
		timer = getattr(self, "timer", None)
		if timer is not None:
			self.pas_ms = 0
			timer.stop()

	def laInregistrare(self, *args):
		self.suspenda()

	def inchide(self):
		self.restauraNativa()
		self.suspenda()
		self.timer.stop()
		from Components.config import config
		config.misc.standbyCounter.removeNotifier(self.opreste)
		try:
			V.initConfig().pornit.removeNotifier(self.laPornire)
		except Exception:
			pass
		events = self.owner.session.nav.record_event
		if self.laInregistrare in events:
			events.remove(self.laInregistrare)
		self.widget = None
		self.timer.callback.remove(self.pasSigur)

	def opreste(self, *args):
		global _activ
		self.audio_asteapta = []
		self.interval_afisat = None
		if self.lucrator:
			self.lucrator.opreste()
			_vechi.append((self.lucrator, self.cititor))
		if self.tap_info is not None:
			inchideTapCandGata(self.lucrator, self.cititor, self.tap_info)
			self.tap_info = None
		self.lucrator = self.cititor = None
		self.nativ_ok = self.post_activ = False
		if self.proba_pana:
			_proba["lucreaza"] = False
		self.proba_pana = 0
		self.semn = None
		self.pcm.clear()
		self.cadre = None
		self.sterge()
		if _activ is self:
			_activ = None

	def sterge(self):
		self.text = ""
		if self.widget is not None:
			self.widget.clearPage()
			self.widget.hide()

	def mesajLipsa(self):
		# Speech on, no key for any service: a message on the TV says where to put it, instead of an empty screen.
		# Only while the person is watching (the bar is the dialog in front, not the screen with the code), not while
		# a key check started from the web page runs; once, then again after LIPSA_DIN_NOU_S or after Off and On.
		canal = getattr(self, "lipsa", None)
		acum = time.monotonic()
		if canal is None or acum < V._cheie_asteptata or acum < getattr(self, "lipsa_dupa", 0):
			return
		if getattr(self.owner.session, "current_dialog", self.owner) is not self.owner:
			return
		self.lipsa_dupa = acum + LIPSA_DIN_NOU_S
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(V.textLipsaCheie(), MessageBox.TYPE_INFO, LIPSA_S, "HdsVorbireCheie")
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
		ales_pe_canal = bool(text_ref and getattr(self.owner, "_hds_vorbire_manuala", None) == text_ref)
		automat = bool(text_ref and getattr(self.owner, "_hds_vorbire_automata", None) == text_ref and
			P.limbaTraducerii() and P.traducerePeCanal())
		proba = self.proba_pana > time.monotonic()
		if self.proba_pana and not proba:
			self.opreste()
			self.motiv = "sunet"
			return
		if (not s.pornit.value and not proba and not automat and not ales_pe_canal) or inStandby or getattr(self.owner.session, "pipshown", False) or nav.getRecordings() or P.infobarActiv(self.owner.session) is not self.owner:
			self.restauraNativa()
			self.suspenda()
			if not s.pornit.value and not ales_pe_canal:
				self.canal_prioritate = None
				self.lipsa_dupa = 0
				self.anulat = self.esec = None
				if not proba and not _proba["pana"]:
					self.rar()
			return
		self.trezeste()
		viteza = getattr(self.owner, "seekstate", None)
		if isinstance(viteza, tuple) and viteza[:3] != (0, 0, 0):
			self.suspenda()
			return
		service = nav.getCurrentService()
		ref = nav.getCurrentlyPlayingServiceReference()
		if service is None or ref is None:
			self.suspenda()
			return
		self.actualizeazaSalt(service)
		if self.lucrator and self.lucrator.stop.is_set():
			self.opreste()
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
		canal = ref.toString()
		manual = mem == P.VORBIRE or getattr(self.owner, "_hds_vorbire_manuala", None) == canal
		if manual:
			mem = P.VORBIRE
		if not proba and mem != P.VORBIRE and P.faraSubtitrariNiciodata():
			self.opreste()
			return
		if self.anulat and self.anulat != canal:
			self.anulat = None		# a channel left alone is tried again after a zap away and back
		if not proba and mem == P.OPRIT:
			self.opreste()
			return
		if not proba and self.anulat == canal:
			self.opreste()
			self.motiv = "sunet"
			return
		epoch = None
		adapter = demux = None
		ts = False
		dvb = None
		captura_fara_api = False
		if canal.startswith("1:"):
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
		if epoch != getattr(self, "native_epoch", epoch):
			self.invalideazaNativa()
			self.opreste()
			self.epoch = epoch
		self.native_epoch = epoch
		if dvb is None and getattr(self, "dvb_avea_marcaj", False):
			self.invalideazaNativa()
			self.opreste()
			self.motiv = "sunet"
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
				self.index_pista = self.pista_la = 0
				self.ultima_auto = None		# a track put here on another channel is not ours on this one
				self.origine_nativa = (canal, self.owner.subtitles_enabled, getattr(self.owner, "selected_subtitle", None))
			self.nativ_ok = True
			self.cfg_nativa = cfg
			piste = P.subtitrari(service, doar_tupluri=True)
			from Components import HdsSubtitrareLipsa
			piste = [p for p in piste if not p.get("tuplu") or HdsSubtitrareLipsa.disponibilaAutomat(p["tuplu"], canal)]
			acum = time.monotonic()
			vazute = self.piste_vazute
			curenta = getattr(self.owner, "selected_subtitle", None)
			if self.owner.subtitles_enabled and curenta:
				vazute.setdefault(tuple(curenta), acum)
			# VRT0712A (AS658, AS662): a subtitle someone else chose stays. Held when the channel has a choice remembered
			# (a track, waited for by HdsPisteLimbi while its page is not listed yet, or "from speech") or when the subtitle
			# on is not the one the rotation below put (the person, HdsPisteLimbi at the zap by the translation language or
			# the preferences, the web page, the SUBT key). Then the rotation puts nothing (before, every 10 s it changed
			# the Arabic subtitle the person had chosen, and at the zap it put another track over the one HdsPisteLimbi
			# had just started) and only that subtitle counts: the other tracks are not waited for, prefera (TACERE without
			# text) and pagina() decide.
			tinuta = bool(mem) or bool(self.owner.subtitles_enabled and curenta and
				not P.aceeasiSubtitrare(curenta, getattr(self, "ultima_auto", None)))
			verificate = tinuta or all(p.get("tuplu") and tuple(p["tuplu"]) in vazute and
				acum - vazute[tuple(p["tuplu"])] >= 10 for p in piste)
			vorbire = self.prioritate.prefera(acum, bool(piste) or self.owner.subtitles_enabled) and verificate
			if not vorbire:
				self.opreste()
				self.nativ_ok = self.post_activ = True
				self.motiv = "traducere" if getattr(self, "nativ_esec", False) else "post"
			# Keep native reception enabled even during speech; rotate empty tracks only, and only when nothing is chosen.
			if piste and not tinuta and not verificate and (not self.owner.subtitles_enabled or (acum - self.pista_la >= 10 and
				(self.prioritate.ultima is None or acum - self.prioritate.ultima >= self.prioritate.TACERE))):
				necercetate = [p for p in piste if p.get("tuplu") and tuple(p["tuplu"]) not in vazute]
				pista = necercetate[0]["tuplu"] if necercetate else None
				if pista:
					puneNativa(self.owner, pista)
					self.ultima_auto = pista
					vazute.setdefault(tuple(pista), acum)
					self.index_pista += 1
				self.pista_la = acum
			if not vorbire:
				return
		if not proba and V.pauzaCota():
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
			self.jurnalSunet(canal, "native speech capture API unavailable; waiting for the matching enigma2 package")
			return
		# PID-ul si demuxul sunt necesare numai cand se preia sunetul. Epoca unui
		# fisier DVB ramane verificata si cat subtitrarea nativa are prioritate.
		pid = RD.pid_audio(service)
		if not canal.startswith("1:"):
			demux = RD.demux_serviciu(service)
		online = "dvb" if canal.startswith("1:") else caleAudio(canal, ref.getPath(), pid, demux)
		cfg = dict(cfg)
		if cfg.get("unde", "internet") != "internet" and cfg.get("limba_audio") == "pista":
			semn_limba = (canal, pid, demux, self.versiune_cfg)
			if getattr(self, "semn_limba_audio", None) != semn_limba:
				self.semn_limba_audio = semn_limba
				try:
					audio = service.audioTracks()
					self.limba_audio = V._traducere().cod2(P.limbaAudio(service, audio.getCurrentTrack(),
						audio.getTrackInfo(audio.getCurrentTrack()).getLanguage()).split("/")[0])
				except Exception:
					self.limba_audio = ""
			cfg["limba_audio"] = self.limba_audio
		nou = (canal, pid, demux, s.serviciu.value, tinta, cfg["recunoastere"], cfg["traducere"], cfg.get("unde"), cfg.get("limba_audio"), adapter, epoch, ts)
		esec = getattr(self, "esec", None)
		if self.semn != nou and not proba and esec and esec[0] == canal and time.monotonic() < esec[2]:
			self.motiv = "sunet"
			return
		if self.semn != nou:
			proba_pana = self.proba_pana
			self.opreste()
			self.nativ_ok = not proba
			self.proba_pana = proba_pana
			if proba:
				_proba["lucreaza"] = True
			# Reap asynchronously, never join a network worker on the main thread.
			_vechi[:] = [(w, c) for w, c in _vechi if w.fir.is_alive() or (c and c.fir.is_alive())]
			if _tap_inchideri:
				curataTap()
			if _vechi or (_activ is not None and _activ is not self):
				return
			if cfg.get("unde", "internet") == "internet" and not any(c.get("cheie") for c in cfg["recunoastere"]):
				self.motiv = "cheie"
				if not proba:
					self.lipsa = canal
				return
			# For DVB use only the service demux, with a separately opened PES filter.
			# No guessing of demux0: it might belong to a recording or another channel.
			if online is None:
				self.motiv = "sunet"
				# right after a zap the PMT (pid, demux) is not there yet: logged only when it lasts
				fara = getattr(self, "fara_cale", None)
				if not fara or fara[0] != canal:
					self.fara_cale = (canal, time.monotonic())
				elif time.monotonic() - fara[1] > 5:
					self.jurnalSunet(canal, "no audio path: pid=%s demux=%s path=%s" % (pid, demux, ref.getPath()[:60]))
				return
			self.lucrator = V.Lucrator(cfg)
			self.lucrator.epoca_audio = (canal, pid, epoch, getattr(self, "urmarire_salt", None))
			self.lucrator.fir.start()
			if online == "dvb":
				if dvb is not None and not V.placaHisilicon():
					self.cititor = V.Cititor(sursaDvb(pid, adapter, demux, ts), self.lucrator)
				else:
					from Components import HdsVorbireSunet
					self.cititor = HdsVorbireSunet.Cititor(self.lucrator, pcm=V.placaHisilicon())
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
			self.sterge()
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
		if self.cititor and self.cititor.motiv:
			detaliu = getattr(self.cititor, "detaliu", "") or self.cititor.motiv
			if isinstance(self.cititor, V.CititorPlayer) and getattr(self, "tap_stat", None):
				detaliu += "; tap %(apeluri)d reads, %(goale)d empty, %(octeti)d bytes, codec %(fel)s" % self.tap_stat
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
		if (isinstance(self.cititor, V.Cititor) or hasattr(self.cititor, "stage")) and self.pazaSunet(service, canal):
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
			self.audio_asteapta = (getattr(self, "audio_asteapta", []) + [rez])[-2:]
		if (getattr(self, "interval_afisat", None) and self.lucrator and
			self.interval_afisat["versiune"] != self.lucrator.versiune):
			self.sterge()
		for rez in list(getattr(self, "audio_asteapta", [])):
			text, delay, serv = rez[:3]
			interval = getattr(rez, "interval", None)
			verdict = self.verificaAudio(interval, service)
			if verdict == "asteapta":
				continue
			self.audio_asteapta.remove(rez)
			if verdict == "vechi":
				continue
			self.esec = None		# sound reached the recogniser: later failures start counting again
			if text:
				if proba:
					_proba.update(text=text, lucreaza=False)
					self.proba_pana = 0
					if self.doar_proba:
						self.opreste()
						return
				self.afiseaza(text, time.monotonic() - interval["inceput"] if interval else delay)
				if interval:
					self.interval_afisat = dict(interval, afisare=time.monotonic())
					self.expira = min(self.expira, interval["inceput"] + V.MAX_VARSTA)
			elif serv in ("serviciu", "model", "cota", "traducere"):
				self.sterge()
				self.motiv = serv
		if self.text and time.monotonic() >= self.expira:
			self.sterge()

	def verificaAudio(self, interval, service):
		if not interval:
			return "bun"  # legacy passive readers; no PTS synchronization claimed
		w = self.lucrator
		acum = time.monotonic()
		if (w is None or interval["versiune"] != w.versiune or interval["epoca"] != w.epoca_audio or
			acum - interval["inceput"] > V.MAX_VARSTA or interval["sfarsit"] > acum + 0.1):
			return "vechi"
		precedent = getattr(self, "interval_afisat", None)
		if precedent and precedent["epoca"] == interval["epoca"] and precedent["ordine"] >= interval["ordine"]:
			return "vechi"
		pts = interval.get("pts_inceput")
		interval["ceas_afisare"] = "monoton"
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
				if diferenta < -0.1:
					return "asteapta"
				if diferenta > V.MAX_VARSTA:
					return "vechi"
		return "bun"

	def jurnalSunet(self, canal, detaliu):
		# One log line per channel and reason: why speech subtitles have no sound (support and model ports).
		if getattr(self, "spus_sunet", None) != (canal, detaliu):
			self.spus_sunet = (canal, detaliu)
			V._jurnal("no sound on %s: %s" % (canal, detaliu))

	def mesajTraducere(self):
		if self.motiv != "traducere":
			return
		acum = time.monotonic()
		if acum < getattr(self, "traducere_mesaj_dupa", 0) or getattr(self.owner.session, "current_dialog", self.owner) is not self.owner:
			return
		self.traducere_mesaj_dupa = acum + 30
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(mesaj("traducere", detaliuTraducere(self)), MessageBox.TYPE_INFO, 8, "HdsVorbireTraducere")

	def mesajSunet(self):
		if getattr(self, "suspendat", False) or self.motiv != "sunet":
			self.mesaj_sunet = None
			return
		if self.motiv != "sunet" or getattr(self.owner.session, "current_dialog", self.owner) is not self.owner:
			return
		ref = self.owner.session.nav.getCurrentlyPlayingServiceReference()
		if ref is None:
			return
		semn = (ref.toString(), V._date.versiune)
		acum = time.monotonic()
		precedent = getattr(self, "mesaj_sunet", None)
		if not precedent or precedent[0] != semn:
			self.mesaj_sunet = (semn, acum)
			return
		if acum - precedent[1] < 6 or getattr(self, "sunet_spus", None) == semn:
			return
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(mesaj("sunet"), MessageBox.TYPE_INFO, 10, "HdsVorbireSunet")
		self.sunet_spus = semn

	def mesajCota(self):
		# VRB0712A: speech paused after repeated quota answers, said once per pause on the TV while the person watches
		# (as the missing-key message), with the service and the time it starts again; no question to answer.
		p = V.pauzaCota()
		if not p or getattr(self.owner.session, "current_dialog", self.owner) is not self.owner:
			return
		semn = V._cota["pana"]
		if _cota_aratata[0] == semn:
			return
		_cota_aratata[0] = semn
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(textCota(), MessageBox.TYPE_INFO, COTA_S, "HdsVorbireCota")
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
		self.piste_vazute = {}
		# Keep bounded old bindings: late translations must be refused by the widget too.

	def actualizeazaSalt(self, service):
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
			self.opreste()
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
			if d.get("salt"):
				self.invalideazaNativa()
				self.sterge()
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
		self.widget.showSample(text)

	def afiseaza(self, text, delay):
		self.text, self.intarziere = text, delay
		self.expira = time.monotonic() + min(8, max(3.2, len(text) / 20.0))
		self.arata(text + ("\n~%.0f s" % delay if time.monotonic() - self.pornit_la < 8 else ""))
		self.motiv = "ascult"
