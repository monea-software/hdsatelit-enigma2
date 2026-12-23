# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Passive log of the first eight seconds of audio after a main DVB zap.

Ten samples, the last one with summary, at most 600 lines in any hour.
ON is the hidden switch. Playback or sound card is not controlled. The
driver is requested only through existing readers, in a single worker without
waiting on the main thread. A blocked worker is not replaced by another.
The format age remains unknown: the HdsSunet cache has no timestamp.
Observed stabilization means the last change followed by equal tests;
iesire_stabila_ms remains ?, without proof of new format acquisitions.

The lines reach us in the beta tester's package only if they pass his cleaning
(HdsBetaTester.clean removes the whole line with a word about conditional
access or with "pass...", HdsDiagnostic.faraDatePersonale the same). Until 0.7.4
each test had the "encrypted" field and, with the sound bar, the "passthrough"
value: only "interrupted" lines arrived (GigaBlue UHD TRIO 4K, sound lost
at zap and after stand-by, 588 forum). Therefore: coded=, and AC3/DTS sent
unchanged is written "direct". The after= field says what was before the
zap: zap (other channel), standby (exit from stand-by) or stream (a station
or a channel on the internet, for example Online Radio).

At the start of a recording (RecordTimer, after record_service.start) a new series
leaves, after=recording, of 30 seconds (TIMPI_INREGISTRARE_MS), with recording=acelasi_canal
or alt_canal (no references in the log). On a SF8008 (0.7.9) the sound of the
watched channel disappeared a few seconds after REC on the same coded channel, and
the test said "start/pcm": the card state does not show if sound frames are still
mai vin cadre de sunet.

On HiSilicon the DVB player, clock and audio decoder can have different IDs.
Compare PTS and decoder counters only within one binding. Decoded frames
are evidence of progress, not proof of audible output.
"""

from collections import deque
import os
import re
import sys
import threading
import time

PORNIT = True
TIMPI_MS = (0, 250, 500, 1000, 2000, 3000, 4000, 5000, 6000, 8000)
# after starting a recording the sound died after "a few seconds": the series lasts 30 s
TIMPI_INREGISTRARE_MS = (0, 1000, 2000, 3000, 5000, 8000, 12000, 16000, 22000, 30000)
MAX_RANDURI_ORA = 600
CEAS_DECODOR = "/proc/msp/sync00"  # Default path on single-clock boards.
_monoton = time.monotonic
_PTS = re.compile(r"(AudLastPts|VidLastPts)\s*:\s*(-?\d{1,12})\b")


def _citesteMSP(dosar, nume):
	"""Worker only. In particular AVPLAY reads may block in the kernel."""
	try:
		with open(os.path.join(dosar, nume), encoding="latin-1") as f:
			return f.read(8192)
	except OSError:
		return ""


def _ceasMSP(dosar, nume):
	valori = dict(_PTS.findall(_citesteMSP(dosar, nume)))
	return {cheie: int(valori[camp]) for cheie, camp in (("sunet", "AudLastPts"), ("imagine", "VidLastPts"))
		if camp in valori}


def _campuriMSP(text):
	# Keep empty fields empty, especially DmxAudPid just before Adec ID.
	campuri = {}
	for linie in text.splitlines():
		for coloana in linie.split("|"):
			nume, sep, valoare = coloana.partition(":")
			if sep:
				campuri[nume.strip()] = valoare.strip()
	return campuri


def _pid(text):
	m = re.match(r"(0x[0-9a-f]{1,8}|\d{1,8})\b", text, re.I)
	if m:
		return _numar(int(m[1], 16 if text.lower().startswith("0x") else 10), 1, 8190)


def _instantaMSP(dosar, playere, piduri):
	"""Prefer a matching live TS over PiP or an ES player. Never break ties by index."""
	candidati = []
	active = 0
	for nume in playere:
		text = _citesteMSP(dosar, nume)
		av = _campuriMSP(text)
		if av.get("CurStatus") != "PLAY" or av.get("Stream Type", "TS") != "TS":
			continue
		active += 1
		perechi = [(cerut, gasit) for cerut, gasit in zip(piduri, (_pid(av.get("VidPid", "")),
			_pid(av.get("DmxAudPid", "")))) if cerut and gasit]
		if any(a != b for a, b in perechi):
			continue
		candidati.append((len(perechi), nume, av, text))
	if not candidati:
		return None
	candidati.sort(key=lambda c: c[0], reverse=True)
	if active > 1 and not candidati[0][0]:
		return None
	if len(candidati) > 1 and candidati[0][0] == candidati[1][0]:
		return None
	return candidati[0][1:]


def _idMSP(av, cheie, prefix, implicit=None):
	nume = av.get(cheie, implicit)
	if nume and re.fullmatch(prefix + r"[0-9]{2}", nume):
		return nume[-2:]


def citesteCeasDecodor(cale=None, piduri=()):
	"""Take one bounded snapshot. Missing or ambiguous clocks allow service PTS fallback."""
	dosar, implicit = os.path.split(cale or CEAS_DECODOR)
	if cale:
		return _ceasMSP(dosar, implicit) or None
	try:
		nume = os.listdir(dosar)
	except OSError:
		return None
	playere = [n for n in nume if re.fullmatch(r"avplay[0-9]{2}", n)]
	if not playere:
		ceasuri = [n for n in nume if re.fullmatch(r"sync[0-9]{2}", n)]
		if len(ceasuri) == 1:
			ceas = _ceasMSP(dosar, ceasuri[0])
			return dict(ceas, sync=ceasuri[0][-2:]) if ceas else None
		active = []
		for n in ceasuri:
			ceas = _ceasMSP(dosar, n)
			if any(pts >= 0 for pts in ceas.values()):
				active.append(dict(ceas, sync=n[-2:]))
		return active[0] if len(active) == 1 else None
	ales = _instantaMSP(dosar, playere, piduri)
	if not ales:
		return None
	player, av, text = ales
	sync = _idMSP(av, "Sync ID", "sync", "sync" + player[-2:])
	adec = _idMSP(av, "Adec ID", "adec")
	ceas = _ceasMSP(dosar, "sync" + sync) if sync else {}
	a = _campuriMSP(_citesteMSP(dosar, "adec" + adec)) if adec else {}
	stare = _alege(a.get("WorkState"), ("start", "stop"))
	canale = a.get("Channels", "")
	cadre = re.fullmatch(r"(\d{1,10})\s*/\s*(\d{1,10})", a.get("FrameNum(Total/Error)", ""))
	# The audio section also contains SendFrame. Only inspect the video section.
	video = re.search(r"SendFrame\(Try/OK\)\s*:\s*\d+/(\d{1,10})", text.partition("Aud Enable")[0])
	if not ceas and not stare and not (video and av.get("Vid Enable") == "TRUE"):
		return None
	ceas.update(avplay=player[-2:], sync=sync, vdec=_idMSP(av, "Vdec ID", "vdec"), adec=adec,
		aud={"TRUE": True, "FALSE": False}.get(av.get("Aud Enable")),
		stare=stare, canale=int(canale) if re.fullmatch(r"\d{1,2}", canale) else None,
		total=int(cadre[1]) if cadre else None, erori=int(cadre[2]) if cadre else None,
		video=int(video[1]) if video and av.get("Vid Enable") == "TRUE" else None)
	return ceas


def cadre(inainte, acum):
	"""Frame status between two readings of the same PTS: come / stopped / missing / ?."""
	if acum is None:
		return None
	if acum < 0:
		return "lipsa"
	if inainte is None or inainte < 0:
		return None
	return "vin" if acum != inainte else "oprite"


def _cadreAudio(ceas, pts, stare):
	"""A disabled AVPLAY audio channel alone cannot establish decoder failure."""
	inainte = pts.pop("adec", None)
	if ceas["stare"] == "start" and ceas["canale"]:
		if ceas["total"] is not None:
			total, erori = ceas["total"], ceas["erori"]
			pts["adec"] = (total, erori)
			if inainte and total > inainte[0] and 0 <= erori - inainte[1] < total - inainte[0]:
				return "vin"
			if inainte == (total, erori) and stare == "oprite":
				return "oprite"
		return "vin" if stare == "vin" else None
	if ceas["aud"] is False:
		if ceas["stare"] == "stop" and ceas["canale"] == 0 and stare != "vin":
			return "lipsa"
		return "vin" if stare == "vin" else None
	return stare


def citesteCeasServiciu(service):
	"""Snapshot of the current decoder, on UI; does not reopen the audio device.
	Existing HDS fields are fed by getPTS(2) and getPTS(1) respectively."""
	try:
		from enigma import iServiceInformation
		info = service.info()
		if info is None:
			return None
		return {"sunet": info.getInfo(iServiceInformation.sUser + 41),
			"imagine": info.getInfo(iServiceInformation.sUser + 40)}
	except (AttributeError, TypeError, RuntimeError):
		return None


def _numar(v, minim=0, maxim=2147483647):
	return v if isinstance(v, int) and minim <= v <= maxim else None


def _volum():
	"""Read the same live state as /api/vol, independently of saved and mixer levels."""
	from enigma import eDVBVolumecontrol
	vc = eDVBVolumecontrol.getInstance()
	if vc is None:
		return None, None
	return _numar(vc.getVolume(), maxim=100), _numar(vc.isMuted(), maxim=1)


def _text(v):
	return "?" if v is None else str(int(v) if isinstance(v, bool) else v)


def _alege(v, permise):
	return v if isinstance(v, str) and v in permise else None


def _iesireAudio(v):
	"""AC3/DTS: downmix or direct (sent unchanged). Not "passthrough": log cleaning removes the line (see above)."""
	return {"downmix": "downmix", "passthrough": "direct"}.get(v) if isinstance(v, str) else None


def _sigur(f):
	def apel(self, *args, **kwargs):
		try:
			return f(self, *args, **kwargs)
		except Exception:
			self._eroare()
	return apel


class JurnalZapAudio:
	def __init__(self):
		self.seq = 0
		self.serie = None
		self.ceas = None
		self.randuri = deque()
		self._fir = None
		self._driver = None
		self._motor = (None, None)
		self._motor_legat = False
		self._dinainte = None  # "standby" / "stream" until the first DVB series after

	def _curataLimita(self, acum):
		while self.randuri and acum - self.randuri[0] >= 3600:
			self.randuri.popleft()

	def _scrie(self, faza, campuri=()):
		acum = _monoton()
		self._curataLimita(acum)
		if len(self.randuri) >= MAX_RANDURI_ORA:
			return
		s = self.serie
		dt = max(0, round((acum - s["t0"]) * 1000)) if s else 0
		mesaj = "[zap-audio] seq=%d dt_ms=%d faza=%s" % (self.seq, dt, faza)
		mesaj += "".join(" %s=%s" % (k, _text(v)) for k, v in campuri)
		# No exceptions, free descriptions, names, or references are exported.
		from Components import HdsJurnal
		self.randuri.append(acum)
		HdsJurnal.info("zap", "zap-audio", mesaj)

	def _opreste(self):
		self.serie = None
		if self.ceas is not None:
			self.ceas.stop()

	def _eroare(self):
		try:
			self._scrie("eroare", (("motiv", "citire-sau-jurnal"),))
		except Exception:
			pass
		try:
			self._opreste()
		except Exception:
			pass

	def _principal(self, nav):
		from enigma import eServiceReference, iServiceInformation
		service = nav.getCurrentService()
		if service is None:
			return None
		ref = nav.getCurrentlyPlayingServiceReference()
		# evStart comes synchronously from pnav.playService, before Navigation
		# publishes the reference. The C++ service already has it. The text is not logged.
		if ref is None:
			info = service.info()
			text = info.getInfoString(iServiceInformation.sServiceref) if info else None
			ref = eServiceReference(text) if text else None
		if ref is None or ref.type != eServiceReference.idDVB or ref.getPath():
			return None
		# DVB provides a seek interface for files or active timeshift, including
		# when the buffer exists but playback is still live. We do not call timeshift().
		if service.seek() is not None:
			return None
		return service, ref

	@_sigur
	def incepe(self, nav, inregistrare=None, volum_flux=False):
		"""Start a DVB series. Live zaps can also request one volume sample for streams."""
		if self.serie is not None:
			self.inchide("inregistrare" if inregistrare else "zap-nou")
		if not PORNIT or nav is None:
			return
		acum = _monoton()
		self._curataLimita(acum)
		timpi = TIMPI_INREGISTRARE_MS if inregistrare else TIMPI_MS
		if len(self.randuri) >= MAX_RANDURI_ORA:
			return
		if self._principal(nav) is None:
			# A stream has no DVB series. Never log its URL or poll the driver.
			if not inregistrare and self._eFlux(nav):
				self._dinainte = "flux"
				if volum_flux:
					self.seq += 1
					volum, mut = _volum()
					self._scrie("volum", (("sursa", "flux"), ("volum", volum), ("mut", mut)))
			return
		# Reserve a complete series and one error or interruption record.
		if len(self.randuri) + len(timpi) + 1 > MAX_RANDURI_ORA:
			return
		self.seq += 1
		self._driver = None
		self.serie = {"nav": nav, "t0": acum, "i": 0, "pista": None,
			"format": None, "intarziere": None, "schimbari": [None, None, None],
			"stabil": None, "repetari": 0, "lipsa_format": True,
			"dupa": "inregistrare" if inregistrare else (self._dinainte or "zap"),
			"timpi": timpi, "inregistrare": inregistrare, "pts": {}}
		if not inregistrare:
			self._dinainte = None
		if self.ceas is None:
			from enigma import eTimer
			self.ceas = eTimer()
			self.ceas.callback.append(self._laCeas)
		if not self._motor_legat:
			from Components import HdsEgalizator
			# stareMotor() also requests the spectrum calculation; we only listen to the
			# motor signals already used by the image, without creating or probing it.
			HdsEgalizator.asculta(self._laMotor)
			self._motor_legat = True
		self._laCeas()

	@_sigur
	def inchide(self, motiv="standby"):
		if self.serie is not None:
			self._scrie("intrerupt", (("motiv", motiv if motiv in ("standby", "inregistrare") else "zap-nou"),))
		if motiv == "standby":
			self._dinainte = "standby"
		self._opreste()

	def _eFlux(self, nav):
		"""True when the service started now is an internet stream (http/https address in the reference)."""
		try:
			ref = nav.getCurrentlyPlayingServiceReference()
			if ref is None:
				from enigma import eServiceReference, iServiceInformation
				service = nav.getCurrentService()
				info = service and service.info()
				text = info.getInfoString(iServiceInformation.sServiceref) if info else None
				ref = eServiceReference(text) if text else None
			cale = (ref.getPath() or "").lower() if ref is not None else ""
		except Exception:
			return False
		return cale.startswith(("http", "rtsp", "rtmp", "udp", "rtp", "mms"))

	@_sigur
	def _laMotor(self, cod):
		# 6 (EGZ, 0.7.5): TV channel, sound moved from the card to the equalizer; the processor path is working
		self._motor = ({1: "merge", 2: "oprit", 3: "eroare", 4: "fara-date", 5: "proba-gata", 6: "merge"}.get(cod), _monoton())

	def _citesteDriver(self, seq, piduri):
		try:
			from Components import HdsSunet, HdsSetariSunet
			fmt = HdsSunet.formatIesire()
			# On this thread citestePlaca -> HdsProcFundal executes the existing
			# reader directly. The stamp belongs to this reading, not the cache.
			placa = HdsSetariSunet.citestePlaca()
			ceas = citesteCeasDecodor(piduri=piduri)
			date = (fmt, placa, _monoton(), False, seq, ceas, piduri)
		except Exception:
			date = (None, None, None, True, seq, None)
		# A slow response of the old zap does not belong to the new series.
		# Generation is checked at consumption too, not just before publication.
		self._driver = date

	def _cereDriver(self, piduri):
		if self._driver is not None and self._driver[4] == self.seq and self._driver[3]:
			return
		if self._fir is None or not self._fir.is_alive():
			seq = self.seq
			self._fir = threading.Thread(target=lambda: self._citesteDriver(seq, piduri), name="HdsZapAudio", daemon=True)
			self._fir.start()
		# No join. decoders() is not cheap: it can read a blocked avplay.

	def _ui(self, nav, service=None):
		mod = sys.modules.get("Screens.InfoBar")
		bara = getattr(getattr(mod, "InfoBar", None), "instance", None)
		session = getattr(bara, "session", None)
		aceeasi = session is not None and getattr(session, "nav", None) is nav
		stare = getattr(bara, "seekstate", None) if aceeasi else None
		redare = {0: "play", 1: "pauza"}.get(stare[0]) if stare else None
		# FrontendStatus is the cache of the session's frontendInfo readings.
		# getFrontendInfo(lockState) would perform another FE_READ_STATUS ioctl.
		screen = getattr(session, "screen", {}) if aceeasi else {}
		try:
			sursa = screen["FrontendStatus"]
		except (KeyError, TypeError):
			sursa = None
		lock = _numar(getattr(sursa, "lock", None), maxim=1) if not getattr(sursa, "suspended", False) else None
		if lock is None and service is not None and sursa is not None:
			try:
				fe = service.frontendInfo()
				date = fe.getFrontendStatus() if fe is not None else None
				lock = _numar(date.get("tuner_locked"), maxim=1) if date else None
			except (AttributeError, OSError, RuntimeError):
				lock = None
		return redare, lock

	def _probe(self, service, ref, nav):
		from enigma import iServiceInformation
		from Components import AVSwitch
		from Components import HdsSetariSunet
		from Components.config import config
		info = service.info()
		criptat = _numar(info.getInfo(iServiceInformation.sIsCrypted), maxim=1) if info else None
		index = pid = codec = None
		tracks = service.audioTracks()
		if tracks is not None:
			index = _numar(tracks.getCurrentTrack())
			if index is not None and index < tracks.getNumberOfTracks():
				track = tracks.getTrackInfo(index)
				pid = _numar(track.getPID(), maxim=8191)
				codec = _alege(track.getDescription(), ("MPEG", "AC3", "AAC", "AAC-HE", "DTS", "DTS-HD", "AC3+", "LPCM"))
			else:
				index = None
		volum, mut = _volum()
		# intarzieriDorite searches memory through Navigation. During evStart the
		# reference may be missing; an implicit zero would not be a valid measurement.
		dorite = (HdsSetariSunet.intarzieriDorite() or {}) if nav.getCurrentlyPlayingServiceReference() is not None else {}
		c = getattr(config, "hds_setari_sunet", None)
		# equal volume: AVC steps (HiSilicon) or Auto Volume Level output (Broadcom, 0.7.7 VOL)
		avc = _alege(getattr(getattr(c, "volum_egal", None), "value", None),
			("oprit", "usor", "puternic", "hdmi", "spdif", "dac"))
		c = getattr(config, "hds_egalizator", None)
		eq = _numar(getattr(getattr(c, "pornit", None), "value", None), maxim=1)
		redare, lock = self._ui(nav, service)
		fel = ref.getData(0)
		campuri = [("serviciu", ("radio" if fel in (2, 10) else "tv") if _numar(fel, minim=1) else None), ("codat", criptat),
			("index", index), ("codec", codec), ("pid", "0x%x" % pid if pid is not None else None),
			("redare", redare), ("lock", lock),
			("ac3_comandat", _iesireAudio(AVSwitch.AUDIO_SCRIS.get("ac3"))),
			("dts_comandat", _iesireAudio(AVSwitch.AUDIO_SCRIS.get("dts"))),
			("intarziere_dorita_ms", _numar(dorite.get("HDMI0"), maxim=500)),
			("intarziere_optic_dorita_ms", _numar(dorite.get("SPDIF0"), maxim=500)),
			("sursa", "dvb"), ("volum", volum), ("mut", mut), ("avc", avc),
			("eq", None if eq is None else ("pornit" if eq else "oprit")),
			("eq_motor", self._motor[0]),
			("eq_motor_varsta_ms", None if self._motor[1] is None else max(0, round((_monoton() - self._motor[1]) * 1000)))]
		# Only plain PID values cross the UI/worker boundary.
		vpid = _numar(info.getInfo(iServiceInformation.sVideoPID), 1, 8190) if info else None
		apid = _numar(info.getInfo(iServiceInformation.sAudioPID), 1, 8190) if info else None
		return campuri, (index, pid, codec), (vpid, _numar(pid, 1, 8190) or apid)

	def _probeDriver(self, ceasServiciu=None, piduri=None):
		date = self._driver
		if date is not None and (date[4] != self.seq or (piduri and len(date) > 6 and date[6] != piduri)):
			date = None
		if date is not None and date[3]:
			raise RuntimeError("cititor")
		fmt, placa, t = date[:3] if date else (None, None, None)
		fmt, placa = fmt or {}, placa or {}
		formate, intarzieri = [], []
		campuri = []
		varsta = None if t is None else max(0, round((_monoton() - t) * 1000))
		for cheie, nume, sufix in (("hdmi", "HDMI0", ""), ("optic", "SPDIF0", "_optic")):
			f = _alege(fmt.get(cheie), ("PCM", "RAW", "BITSTREAM", "Bitstream", "bitstream", "pcm"))
			f = "pcm" if f in ("PCM", "pcm") else ("bitstream" if f else None)
			p = placa.get(nume) or {}
			intarziere = _numar(p.get("intarziere"), maxim=500)
			formate.append(f)
			intarzieri.append(intarziere)
			stare = _alege(p.get("stare"), ("start", "stop", "START", "STOP", "OPEN START", "OPEN STOP"))
			campuri.extend((("iesire" + sufix, f), ("iesire" + sufix + "_varsta_ms", None),
				("placa" + sufix + "_varsta_ms", varsta if p else None),
				("stare" + sufix + "_placa", stare.replace(" ", "_").lower() if stare else None),
				("mut" + sufix + "_placa", _numar(p.get("mut"), maxim=1)),
				("volum" + sufix + "_placa", _numar(p.get("volum"), maxim=100)),
				("intarziere" + sufix + "_placa_ms", intarziere)))
		ceas = date[5] if date and len(date) > 5 else None
		sursa = ("msp", date[6] if date and len(date) > 6 else None)
		if ceas and "sync" in ceas:
			sursa += tuple(ceas.get(k) for k in ("avplay", "sync", "adec", "vdec"))
			campuri.append(("sync", ceas["sync"]))
			if "avplay" in ceas:
				campuri.extend((("av", ceas["avplay"]), ("vdec", ceas["vdec"]), ("aud", ceas["aud"]),
					("adec", "/".join(_text(ceas[k]) for k in ("adec", "stare", "canale", "total")))))
		if ceas is None and ceasServiciu is not None:
			ceas, t = ceasServiciu, _monoton()
			sursa = ("serviciu", piduri)
		if ceas is not None and self.serie is not None:
			if self.serie.get("pts_sursa", sursa) != sursa:
				self.serie["pts"] = {}
			self.serie["pts_sursa"] = sursa
		masurate = self._cadre(ceas, t)
		campuri.extend(masurate)
		if dict(masurate).get("cadre_sunet") == "oprite" and "avplay" not in ceas:
			campuri.append(("diagnostic_sunet", '"sunet mut"'))
		return campuri, tuple(formate), tuple(intarzieri)

	def _cadre(self, ceas, t):
		"""Compare fresh samples only. An idle clock may coexist with a running decoder."""
		s = self.serie
		pts = s.setdefault("pts", {}) if s is not None else {}
		rez = []
		for cheie in ("sunet", "imagine"):
			acum = ceas.get(cheie) if ceas else None
			inainte = pts.get(cheie)
			if not ceas or t is None:
				stare = None
			elif inainte is not None and inainte[1] == t:
				stare = None
			else:
				stare = cadre(inainte[0] if inainte else None, acum)
				pts[cheie] = (acum, t)
				if "avplay" in ceas:
					if cheie == "sunet":
						stare = _cadreAudio(ceas, pts, stare)
					elif ceas["video"] is not None:
						precedent = pts.get("video")
						pts["video"] = ceas["video"]
						if precedent is not None and ceas["video"] > precedent:
							stare = "vin"
						elif stare == "lipsa" and ceas["video"]:
							stare = None
			rez.append(("cadre_" + cheie, stare))
		return rez

	def _schimbari(self, pista, formate, intarzieri, dt):
		s = self.serie
		pista_schimbata = None
		for i, (cheie, nou) in enumerate((("pista", pista), ("format", formate), ("intarziere", intarzieri))):
			vechi = s[cheie]
			comparabile = vechi is not None and any(a is not None and b is not None for a, b in zip(vechi, nou))
			schimbat = comparabile and any(a != b for a, b in zip(vechi, nou) if a is not None and b is not None)
			if comparabile:
				s["schimbari"][i] = (s["schimbari"][i] or 0) + int(schimbat)
			if cheie == "pista":
				pista_schimbata = "schimbata" if schimbat else ("aceeasi" if comparabile else None)
			if cheie == "format":
				cunoscut = any(v is not None for v in nou)
				if not cunoscut:
					s["stabil"], s["repetari"] = None, 0
				elif schimbat or s["stabil"] is None or s["lipsa_format"] or nou != vechi:
					s["stabil"], s["repetari"] = dt, 1
				else:
					s["repetari"] += 1
				s["lipsa_format"] = not cunoscut
			s[cheie] = nou
		return pista_schimbata

	@_sigur
	def _laCeas(self):
		s = self.serie
		if s is None:
			return
		if not PORNIT:
			self.inchide()
			return
		timpi = s.get("timpi") or TIMPI_MS
		dt = max(0, round((_monoton() - s["t0"]) * 1000))
		if dt < timpi[s["i"]]:
			self.ceas.start(timpi[s["i"]] - dt, True)
			return
		principal = self._principal(s["nav"])
		if principal is None:
			self.inchide("serviciu-oprit")
			return
		campuri, pista, piduri = self._probe(principal[0], principal[1], s["nav"])
		self._cereDriver(piduri)
		date = self._driver
		areCeas = date is not None and date[4] == self.seq and len(date) > 6 and date[6] == piduri and date[5] is not None
		driver, formate, intarzieri = self._probeDriver(None if areCeas else citesteCeasServiciu(principal[0]), piduri)
		dorite = dict(campuri)
		intarzieri += (dorite["intarziere_dorita_ms"], dorite["intarziere_optic_dorita_ms"])
		p = self._schimbari(pista, formate, intarzieri, dt)
		final = dt >= timpi[-1]
		faza = "final" if final else ("start" if s["i"] == 0 else "proba")
		if s["i"] == 0 or final:
			campuri.insert(0, ("dupa", s["dupa"]))
			if s.get("inregistrare"):
				campuri.insert(1, ("inregistrare", s["inregistrare"]))
		campuri.append(("pista", p))
		campuri.extend(driver)
		if final:
			campuri.extend(zip(("schimbari_pista", "schimbari_format", "schimbari_intarziere"), s["schimbari"]))
			campuri.append(("iesire_stabila_ms", None))
			campuri.append(("iesire_observata_stabila_ms", s["stabil"] if s["repetari"] >= 2 else None))
		self._scrie(faza, campuri)
		if final:
			self._opreste()
			return
		s["i"] += 1
		# If the UI loop is delayed, we skip missed samples; we do not invent the past
		# and do not write bursts of lines with the same reading.
		while s["i"] < len(timpi) - 1 and timpi[s["i"]] <= dt:
			s["i"] += 1
		ramase = timpi[s["i"]] - round((_monoton() - s["t0"]) * 1000)
		self.ceas.start(max(1, ramase), True)

	@_sigur
	def laInregistrare(self, nav, ref_inregistrare):
		"""A recording has just started (RecordTimer): a 30 s series on the watched channel, if it is a live DVB channel.
		References are compared here and not written to the log."""
		if not PORNIT or nav is None:
			return
		privit = nav.getCurrentlyPlayingServiceReference()
		acelasi = False
		try:
			acelasi = privit is not None and ref_inregistrare is not None and \
				privit.toCompareString() == ref_inregistrare.toCompareString()
		except Exception:
			acelasi = False
		self.incepe(nav, "acelasi_canal" if acelasi else "alt_canal")


_jurnal = JurnalZapAudio()


def incepe(nav=None):
	try:
		if nav is None:
			import NavigationInstance
			nav = NavigationInstance.instance
		_jurnal.incepe(nav, volum_flux=True)
	except Exception:
		_jurnal._eroare()


def laInregistrare(ref_inregistrare=None, nav=None):
	"""From RecordTimer, after record_service.start() has succeeded."""
	try:
		if nav is None:
			import NavigationInstance
			nav = NavigationInstance.instance
		_jurnal.laInregistrare(nav, ref_inregistrare)
	except Exception:
		_jurnal._eroare()


def inchide(motiv="standby"):
	try:
		_jurnal.inchide(motiv)
	except Exception:
		_jurnal._eroare()
