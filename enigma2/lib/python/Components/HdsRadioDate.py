# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsRadioDate.py: data for the active radio station, the same for the radio screen on the TV
# (Screens/HdsEcranRadio.py) and for the web page (Plugins/Extensions/HdsWebControl/radio_web.py).
#
# Source:
# - name, provider, list number: service and its reference;
# - current broadcast from EIT (info.getEvent(0)), next ones from EPG cache (lookupEvent "IBDT" for 6 hours);
# - radio text, song (RT+) and RaSS sign: kernel RDS decoder (service.rdsDecoder());
# - codec, language, and tracks from PMT; bitrate, sampling, and mode (stereo, joint stereo, mono) from the stream
#   analyzer (Components/HdsRadioAnaliza.py), when running;
# - Satellite, frequency, polarization, SR, FEC, system and modulation: service transponder, using common skin functions
#   (Components/Converter/HdsCommon.py), or the transponder from the channel list if no tuner is available (tuning
#   failed, emulator).
# - signal: tuner (quality in percent and signal-to-noise ratio in dB). The
# "is radio" classification is that of the bar (HdsInfo: service type 2 or 0x0A, DAB, audio-only stream, recording
# without video); if the bar module cannot be used, the service type rule remains.
#
# All functions run on the enigma2 thread and are short (a few calls to the service, one lookupEvent). No public
# function throws: without data, they return empty fields.

import time
import sys
from urllib.parse import urlsplit

RADIO_STYPES = (2, 10)
EPG_ORE = 6


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _u(s):
	if s is None:
		return u""
	if isinstance(s, bytes):
		return s.decode("utf-8", "replace")
	return u"%s" % s


def _curata_nume(nume):
	# DVB highlight signs (0x86, 0x87) from names coming from the broadcaster are not shown
	return _u(nume).replace(u"\u0086", u"").replace(u"\u0087", u"").strip()


def _C():
	try:
		from Components.Converter import HdsCommon
		return HdsCommon
	except Exception:
		return None


class _Sursa(object):
	"""What HdsCommon.Reader expects from a source: service and reference."""
	__slots__ = ("service", "serviceref")

	def __init__(self, service, serviceref):
		self.service = service
		self.serviceref = serviceref


def tip_serviciu(ref_text):
	"""Service type from the DVB reference (third field, in hex) or -1."""
	f = _u(ref_text).split(u":")
	if len(f) > 2:
		try:
			return int(f[2], 16)
		except ValueError:
			return -1
	return -1


def este_radio_ref(ref_text):
	"""Reference-based only: service type 2 or 0x0A (like the enigma2 radio list)."""
	return tip_serviciu(ref_text) in RADIO_STYPES


def este_radio(service, ref_text):
	"""Bar classification (HdsInfo._radio_calc) on the running service; otherwise, by reference."""
	if este_radio_ref(ref_text):
		return True
	C = _C()
	if C is None or service is None:
		return False
	try:
		from Components.Converter.HdsInfo import HdsInfo
		r = C.Reader(_Sursa(service, None), None)
		return bool(HdsInfo._radio_calc(None, r))
	except Exception:
		return False


def _cheie_ref(text):
	return u":".join(_u(text).split(u":")[:10]).lower()


def adresa_publica(ref_text):
	"""Like IPTV: origin only, without account, path, parameters, fragment, or player headers. The
	path may contain the username and password even without userinfo; never displayed."""
	try:
		campuri = _u(ref_text).split(u":", 10)
		if len(campuri) != 11:
			return u""
		# The reference writes ":" in the address as %3a, so a single remaining ":" separates the station name (eServiceReference).
		camp = campuri[10]
		parti = camp.split(u":")
		if len(parti) == 2 and u"@" not in parti[1] and not parti[1].split(u"/", 1)[0].isdigit():
			camp = parti[0]
		cale = camp.replace("%3a", ":").replace("%3A", ":")
		p = urlsplit(cale.split("|", 1)[0])
		if p.scheme.lower() not in ("http", "https") or not p.hostname:
			return u""
		# RadioOnline reference is a local redirect. Only the snapshot already loaded by the plugin,
		# without importing the plugin, reading favorites, or resolving the address on the enigma2 thread.
		if p.hostname == "127.0.0.1" and p.port == 8895 and p.path.startswith("/radio/"):
			modul = sys.modules.get("Plugins.Extensions.RadioOnline.adrese")
			functie = getattr(modul, "origine_publica", None)
			public = functie(cale) if functie is not None else u""
			if public:
				return public
		gazda = p.hostname
		if any(ord(c) < 33 or c in "<>\\%" for c in gazda):
			return u""
		if ":" in gazda:
			gazda = "[" + gazda + "]"
		port = (":%d" % p.port) if p.port else u""
		return p.scheme.lower() + "://" + gazda + port
	except (TypeError, ValueError):
		return u""


def ref_publica(ref_text):
	"""Reference for JSON/diagnostic; the real reference remains only in navigation."""
	text = _u(ref_text)
	campuri = text.split(u":", 10)
	if len(campuri) == 11 and campuri[10]:
		return u":".join(campuri[:10]) + u":" + adresa_publica(text).replace(":", "%3a")
	return text


def date_online(service):
	"""Copy already calculated on playback threads: no network or device reading on the enigma2 thread."""
	try:
		from enigma import iServiceInformation
		info = service.info() if service is not None else None
		cheie = getattr(iServiceInformation, "sHdsRadioOnline", None)
		d = info.getInfoObject(cheie) if info is not None and cheie is not None else None
		return dict(d) if isinstance(d, dict) else {}
	except Exception:
		return {}


def ref_curenta(session):
	"""(reference, text) of the running service. At evStart, Navigation.playService has not yet set the new reference
	(currentlyPlayingServiceReference changes after the kernel starts the service, and evStart arrives during startup),
	so the text comes from the service itself (sServiceref); the navigation reference is used when it is the same (has the
	number from the list)."""
	try:
		ref = session.nav.getCurrentlyPlayingServiceReference()
	except Exception:
		ref = None
	text_nav = _u(ref.toString()) if ref is not None else u""
	text = u""
	try:
		service = session.nav.getCurrentService()
		info = service.info() if service is not None else None
		if info is not None:
			text = _info_text(info, "sServiceref")
	except Exception:
		text = u""
	if text and _cheie_ref(text) != _cheie_ref(text_nav):
		try:
			from enigma import eServiceReference
			return eServiceReference(str(text)), text
		except Exception:
			return None, text
	return ref, (text_nav or text)


def nume_serviciu(ref):
	if ref is None:
		return u""
	try:
		from ServiceReference import ServiceReference
		return _curata_nume(ServiceReference(ref).getServiceName())
	except Exception:
		return u""


def numar_in_lista(ref):
	"""Station number in the list from which it started: from the reference, on images that keep it there (getChannelNum); in
	the image's enigma2, the reference has no number, so the position in the bouquet list (HdsInfo.numar_in_lista). 0 = none."""
	fn = getattr(ref, "getChannelNum", None)
	if fn is not None:
		try:
			return int(fn() or 0)
		except Exception:
			return 0
	if ref is None:
		return 0
	try:
		from Components.Converter.HdsInfo import numar_in_lista as numar
	except ImportError:
		return 0
	return numar(ref)


def _eveniment(info, n):
	try:
		ev = info.getEvent(n)
	except Exception:
		return None
	if not ev:
		return None
	try:
		titlu = _u(ev.getEventName()).strip()
		inceput = int(ev.getBeginTime() or 0)
		durata = int(ev.getDuration() or 0)
	except Exception:
		return None
	if not titlu:
		return None
	return {"inceput": inceput, "durata": durata, "titlu": titlu[:160]}


def _epg_cache(ref_text, ore=EPG_ORE):
	"""[(start, duration, title)] from the EPG cache, from now on, in chronological order."""
	f = _u(ref_text).split(u":")
	if len(f) < 10 or f[0] != u"1":
		return []
	cheie = u":".join(f[:10]) + u":"
	try:
		from enigma import eEPGCache
		lst = eEPGCache.getInstance().lookupEvent(["IBDT", (str(cheie), 0, -1, int(ore * 60))])
	except Exception:
		return []
	rez = []
	vazute = set()
	for e in (lst or [])[:40]:
		try:
			eid = int(e[0])
			inceput = int(e[1])
			durata = int(e[2])
			titlu = _u(e[3]).strip()
		except Exception:
			continue
		if inceput <= 0 or not titlu or eid in vazute:
			continue
		vazute.add(eid)
		rez.append({"inceput": inceput, "durata": max(0, durata), "titlu": titlu[:160]})
	rez.sort(key=lambda x: x["inceput"])
	return rez


def epg(info, ref_text, cate, acum=None):
	"""{"now": {...} or None, "next": [...]} or None when the station is not broadcasting anything."""
	if acum is None:
		acum = time.time()
	cur = _eveniment(info, 0) if info is not None else None
	din_cache = _epg_cache(ref_text)
	if cur is None:
		for e in din_cache:
			if e["inceput"] <= acum < e["inceput"] + e["durata"]:
				cur = e
				break
	urm = []
	prag = (cur["inceput"] + max(cur["durata"], 1) - 1) if cur else acum
	for e in din_cache:
		if e["inceput"] > prag and len(urm) < cate:
			urm.append(e)
	if not urm and info is not None:
		e = _eveniment(info, 1)
		if e is not None and e["inceput"] > prag:
			urm.append(e)
	if cur is None and not urm:
		return None
	if cur is not None:
		cur = dict(cur)
		sfarsit = cur["inceput"] + cur["durata"]
		if cur["durata"] > 0 and cur["inceput"] <= acum <= sfarsit:
			cur["progres"] = int(100 * (acum - cur["inceput"]) / cur["durata"])
			cur["ramas_min"] = int((sfarsit - acum + 59) // 60)
		else:
			cur["progres"] = -1
			cur["ramas_min"] = -1
	return {"acum": cur, "urmatoare": urm}


def rds(service, session=None):
	"""{"text": RadioText, "track": RT+ (artist and title), "rass": True when the station has RaSS pages}.
	Texts pass through Components/HdsRdsText.py: taken only after the RDS decoder announces a good message for
	the running service (none comes for AAC) and only if they are valid text, decoded in their character set. A station
	from a location added by an extension provides its own text when known (DAB+ via USB: station text or why there is no sound)."""
	din_loc = _rds_din_loc(service)
	if din_loc is not None:
		return din_loc
	rez = {"text": u"", "piesa": u"", "rass": False}
	try:
		dec = service.rdsDecoder() if service is not None else None
	except Exception:
		dec = None
	if not dec:
		rez["piesa"] = _piesa_din_flux(service)
		return rez
	try:
		from Components import HdsRdsText as T
		if session is not None:
			T.urmareste(getattr(session, "nav", None))
		rez["text"] = T.text_decodor(dec, T.TEXT)
		rez["piesa"] = T.text_decodor(dec, T.PIESA)
	except Exception:
		pass
	try:
		masca = dec.getRassInteractiveMask()
		rez["rass"] = bool(masca and masca[0] & 1)
	except Exception:
		pass
	return rez


def _rds_din_loc(service):
	"""{"text", "track", "rass", "image"} from the location extension or from the satellite DAB relay, or None for any other service.
	A regular channel has no path and exits on the spot. "image": path of the image sent by the station (MOT SlideShow), or "" when
	there is none or the "DAB station images" setting is set to No."""
	try:
		info = service.info() if service is not None else None
		campuri = _info_text(info, "sServiceref").split(u":") if info is not None else []
		if len(campuri) <= 10 or not campuri[10]:
			return None
		d = _dab_din_releu(campuri[10])
		if d is None:
			from Components.HdsLocuriLista import dateRadio
			d = dateRadio(campuri[10])
		if not isinstance(d, dict):
			return None
		return {"text": _u(d.get("text") or u""), "piesa": _u(d.get("piesa") or u""), "rass": bool(d.get("rass")),
			"imagine": _imagine_aleasa(d.get("imagine"))}
	except Exception:
		return None


def _dab_din_releu(cale):
	"""DAB / DAB+ station from satellite, via local relay (http://127.0.0.1:<port>/dab/<feed>/<SID>.ts): station text (DLS) and
	its image, written by the relay in the station folder (Hds/DabT2/dab/motor/pad.py). None for any other path."""
	try:
		from Hds.DabT2.dab.motor import pad
	except Exception:
		return None
	dosar = pad.dosar_din_cale(cale)
	if dosar is None:
		return None
	return {"text": pad.text_din_dosar(dosar), "piesa": u"", "rass": False, "imagine": pad.imagine_din_dosar(dosar)}


def _imagine_aleasa(cale):
	"""Station image path, if it exists and the user has not disabled images; otherwise ""."""
	if not cale or not isinstance(cale, str):
		return u""
	try:
		from Components import HdsRadioSetari as S
		if not S.valoare("imagini_dab"):
			return u""
	except Exception:
		pass
	return cale


def _piesa_din_flux(service):
	"""An internet stream has no RDS: the song comes from the stream tags (ICY), when the station sends it. Internet data: passes through
	the same text check as RDS. The station name used as a title is not a song."""
	try:
		info = service.info() if service is not None else None
		if info is None:
			return u""
		titlu = _info_text(info, "sTagTitle").strip()
		artist = _info_text(info, "sTagArtist").strip()
		if artist and titlu and artist.lower() not in titlu.lower():
			titlu = u"%s, %s" % (artist, titlu)
		elif artist and not titlu:
			titlu = artist
		if not titlu or u"://" in titlu:
			return u""
		from Components import HdsRdsText as T
		titlu = T.curata(titlu)
		return titlu if T.e_text_valid(titlu) else u""
	except Exception:
		return u""


def _info_int(info, nume):
	try:
		from enigma import iServiceInformation
		return int(info.getInfo(getattr(iServiceInformation, nume)))
	except Exception:
		return -1


def _info_text(info, nume):
	try:
		from enigma import iServiceInformation
		return _u(info.getInfoString(getattr(iServiceInformation, nume)))
	except Exception:
		return u""


def pid_audio(service):
	"""PID of the running audio track (sAudioPID, otherwise current track), or -1."""
	try:
		info = service.info()
	except Exception:
		return -1
	pid = _info_int(info, "sAudioPID") if info else -1
	if pid > 0:
		return pid
	C = _C()
	if C is None:
		return -1
	try:
		randuri, cur = C.Reader(_Sursa(service, None), None).track_list()
		if randuri:
			return int(randuri[cur if cur >= 0 else 0][2])
	except Exception:
		pass
	return -1


def demux_serviciu(service):
	"""Data demultiplexer number of the running service (iStreamableService.getStreamingData()["demux"],
	lib/service/servicedvb.cpp), or None when the image does not provide it (file, stream, service without PMT yet)."""
	try:
		s = service.stream()
		d = s and s.getStreamingData()
	except Exception:
		return None
	if isinstance(d, dict):
		n = d.get("demux")
		if isinstance(n, int) and 0 <= n < 16:
			return n
	return None


def numar_tuner(service):
	try:
		from enigma import iFrontendInformation
		fe = service.frontendInfo()
		return int(fe.getFrontendInfo(iFrontendInformation.frontendNumber)) if fe else -1
	except Exception:
		return -1


def _semnal(service, ref_text, C):
	"""Signal (power, "power") and quality (signal-to-noise ratio, "quality") in percent, like the SIGNAL and QUALITY bars
	on the TV bar (Converter/HdsSignal: Signal = power, Quality = quality); "percent" remains the quality, for those who
	read it before. For a DAB+ station / DVB-T2 program via relay (local stream, no own tuner), the values are those of
	the tuner holding the carrier (HdsCommon.frontend_status, from receptie.json): "carrier" is True and "tuner"
	is its letter; without reading the controller, everything remains None ("stream": service has no own tuner;
	"relay": it has a carrier, so data is missing, not the signal)."""
	rez = {"procent": None, "putere": None, "calitate": None, "db": None, "blocat": None, "purtator": False,
		"tuner": u"", "flux": False, "releu": False}
	if service is None or C is None:
		return rez
	try:
		rez["flux"] = bool(ref_text) and C.ref_din_flux(ref_text)
		rez["releu"] = rez["flux"] and C.flux_releu(ref_text)
	except Exception:
		rez["flux"] = False
	try:
		st = C.frontend_status(service, ref_text, ("quality", "power", "lock", "number")) or {}
	except Exception:
		st = {}
	q = C.percent16(st.get("quality")) if st.get("quality") is not None else None
	p = C.percent16(st.get("power")) if st.get("power") is not None else None
	rez["procent"] = q
	rez["calitate"] = q
	rez["putere"] = p
	if st.get("lock") is not None and st.get("lock") >= 0:
		rez["blocat"] = bool(st.get("lock"))
	if st.get("purtator"):
		rez["purtator"] = True
		n = st.get("number")
		if isinstance(n, int) and 0 <= n <= 25:
			rez["tuner"] = u"%c" % (65 + n)
	if rez["flux"]:
		return rez               # enigma2 gives 0 dB for a channel without a tuner.
	try:
		from enigma import iFrontendInformation
		fe = service.frontendInfo()
		c = getattr(iFrontendInformation, "signalQualitydB", None)
		if fe and c is not None:
			v = int(fe.getFrontendInfo(c))
			if 0 < v < 10000:
				rez["db"] = v / 100.0
	except Exception:
		pass
	return rez


def _receptie(r, ref_text, C):
	rez = {"fel": "", "satelit": u"", "pozitie": u"", "frecventa": u"", "polarizare": u"", "sr": u"", "fec": u"",
		"sistem": u"", "modulatie": u"", "din_lista": False}
	if C is None:
		return rez
	try:
		tp, kk = C.reader_etp(r) if r is not None else ({}, "")
	except Exception:
		tp, kk = {}, ""
	if not tp and ref_text:
		try:
			tp = C.static_tp(ref_text) or {}
			kk = C.tp_kind(tp)
			rez["din_lista"] = bool(tp)
		except Exception:
			tp, kk = {}, ""
	if not tp or not kk:
		return rez
	rez["fel"] = kk
	try:
		if kk == "s":
			pos = C.ival(tp, "orbital_position")
			if pos >= 0:
				rez["satelit"] = C.sat_full(pos)
				rez["pozitie"] = C.orbital(pos)
			cheie = C.SAT_POL_KEY.get(C.ival(tp, "polarization"))
			rez["polarizare"] = C.SAT_POL.get(C.ival(tp, "polarization"), u"")
			rez["polarizare_text"] = C.tr(cheie) if cheie else u""
		elif kk == "c":
			rez["satelit"] = C.tr("rec_cable")
		elif kk == "t":
			rez["satelit"] = C.tr("rec_terr")
		mhz = C.to_mhz(tp.get("frequency"))
		rez["frecventa"] = (C.fmt_mhz(mhz) + u" MHz") if mhz is not None else u""
		if kk in ("s", "c"):
			rez["sr"] = C.symbol_rate(tp)
		if kk in ("s", "c", "t"):
			rez["fec"] = C.fec_text(tp, kk)
		rez["sistem"] = C.system_text(tp, kk)
		rez["modulatie"] = C.modulation_text(tp, kk)
	except Exception:
		pass
	return rez


def _sunet(r, analiza, C, online=None):
	rez = {"codec": u"", "limba": u"", "piste": 0, "debit": 0, "debit_masurat": False, "esantionare": 0, "mod": u"",
		"canale": 0, "lfe": False}
	if r is not None and C is not None:
		try:
			n, codec, limba = r.audio()
			rez["piste"] = int(n or 0)
			rez["codec"] = _u(codec)
			rez["limba"] = _u(limba)
		except Exception:
			pass
	if online:
		for cheie in ("codec", "debit", "esantionare", "canale"):
			if online.get(cheie):
				rez[cheie] = online[cheie]
		rez["debit_masurat"] = bool(online.get("debit_aprox"))
	if analiza:
		# The analyzer knows the sound type for any format (MPEG, AAC, AC-3, E-AC-3, DTS, PCM).
		if analiza.get("codec") and analiza.get("format"):
			rez["codec"] = analiza["codec"]
		for cheie in ("debit", "esantionare", "mod", "canale", "lfe"):
			if analiza.get(cheie):
				rez[cheie] = analiza[cheie]
		if analiza.get("debit"):
			rez["debit_masurat"] = bool(analiza.get("debit_aprox", analiza.get("format") == "aac"))
	return rez


def date(session, cate_epg=3, analiza=None, acum=None):
	"""All data of the running station, as a Python dictionary of values (also for JSON)."""
	ref, ref_text = ref_curenta(session)
	try:
		service = session.nav.getCurrentService()
	except Exception:
		service = None
	try:
		info = service.info() if service is not None else None
	except Exception:
		info = None
	C = _C()
	r = None
	if C is not None and service is not None:
		try:
			r = C.Reader(_Sursa(service, ref), None)
		except Exception:
			r = None
	nume = nume_serviciu(ref)
	d = {
		"ref": ref_text,
		"radio": bool(ref_text) and este_radio(service, ref_text),
		"nume": nume,
		"furnizor": _info_text(info, "sProvider").strip() if info is not None else u"",
		"numar": numar_in_lista(ref),
		"epg": epg(info, ref_text, cate_epg, acum),
		"rds": rds(service, session),
		"receptie": _receptie(r, ref_text, C),
		"semnal": _semnal(service, ref_text, C),
		"sunet": _sunet(r, analiza, C, date_online(service)),
		"adresa": adresa_publica(ref_text) if ref_text.startswith("4097:") else u"",
		"acces": None,
		"analiza": analiza or {},
	}
	if r is not None:
		try:
			d["acces"] = r.acces()
		except Exception:
			pass
	return d


def rapid(d, session, analiza=None, acum=None, cu_rds=False):
	"""The part that changes frequently, over the `d` data from the last date(): signal, sound from the analyzer, and
	elapsed time of the current program; with cu_rds=True and radio text. No EPG searches (those are done by date())."""
	if acum is None:
		acum = time.time()
	d = dict(d)
	try:
		service = session.nav.getCurrentService()
	except Exception:
		service = None
	C = _C()
	r = None
	if C is not None and service is not None:
		try:
			r = C.Reader(_Sursa(service, None), None)
		except Exception:
			r = None
	d["semnal"] = _semnal(service, d.get("ref", u""), C)
	d["adresa"] = adresa_publica(d.get("ref", u"")) if _u(d.get("ref")).startswith("4097:") else u""
	d["sunet"] = _sunet(r, analiza, C, date_online(service))
	d["analiza"] = analiza or {}
	# The text of a station from a location does not come via evUpdatedRadioText: it is read at every refresh, only from the extension memory.
	din_loc = _rds_din_loc(service)
	if din_loc is not None:
		d["rds"] = din_loc
	elif cu_rds:
		d["rds"] = rds(service, session)
	ep = d.get("epg")
	cur = ep.get("acum") if ep else None
	if cur:
		cur = dict(cur)
		sfarsit = cur["inceput"] + cur["durata"]
		if cur["durata"] > 0 and cur["inceput"] <= acum <= sfarsit:
			cur["progres"] = int(100 * (acum - cur["inceput"]) / cur["durata"])
			cur["ramas_min"] = int((sfarsit - acum + 59) // 60)
		else:
			cur["progres"] = -1
			cur["ramas_min"] = -1
		d["epg"] = dict(ep, acum=cur)
	return d


def cu_receptie_flux(d, receptie):
	"""Completes data from the memory copy of the DAB carrier of this SID. Without
	reading the common skin file, which may belong to another station.
	"""
	if not receptie or receptie.get("sref_redat") != d.get("ref"):
		return d
	d = dict(d)
	p = receptie.get("purtator") or {}

	class Cititor(object):
		def kind(self):
			return "dab_relay"

		def carrier_tp(self):
			return p

		def _memo(self, cheie, functie):
			return functie()

	d["receptie"] = _receptie(Cititor(), d.get("ref", ""), _C())
	semnal = dict(d.get("semnal") or {})
	semnal.update({"flux": True, "releu": True, "purtator": True,
		"putere": p.get("semnal"), "procent": p.get("calitate"), "calitate": p.get("calitate"),
		"blocat": p.get("prins"), "db": None,
		"tuner": chr(65 + p["tuner"]) if isinstance(p.get("tuner"), int) and 0 <= p["tuner"] <= 25 else ""})
	d["semnal"] = semnal
	dab = receptie.get("dab") or {}
	sunet = dict(d.get("sunet") or {})
	if dab.get("codec"):
		sunet["codec"] = dab["codec"]
	if dab.get("kbit"):
		sunet["debit"] = dab["kbit"]
	d["sunet"] = sunet
	if dab.get("ansamblu"):
		d["furnizor"] = dab["ansamblu"]
	return d


def semnal_acum(session):
	"""Signal of the running channel, short, for the web start page (GET /api/statusinfo): {"power",
	"quality"} in percent or None, "text" (row next to the bars, like on the radio screen: carrier tuner, system, "no
	signal" / "no data from tuner") and "weak". Same values as the SIGNAL and QUALITY bars on the TV; for a DAB+
	station / DVB-T2 program via relay, those of the tuner holding the carrier. No EPG and no RDS."""
	ref, ref_text = ref_curenta(session)
	try:
		service = session.nav.getCurrentService()
	except Exception:
		service = None
	rez = {"putere": None, "calitate": None, "text": u"", "slab": False}
	C = _C()
	if service is None or C is None or not ref_text:
		return rez
	# File playback (recording, movie): no tuner signal; nothing, like on the TV (skin covers SIGNAL / QUALITY
	# boxes with HdsInfo IsFile). Timeshift remains on the channel, with the tuner signal.
	if este_fisier(ref_text):
		return rez
	try:
		r = C.Reader(_Sursa(service, ref), None)
	except Exception:
		r = None
	d = {"receptie": _receptie(r, ref_text, C), "semnal": _semnal(service, ref_text, C)}
	rez["putere"], rez["calitate"] = procente_semnal(d)
	rez["text"] = text_semnal(d)
	rez["slab"] = bool(semnal_slab(d))
	return rez


def este_fisier(ref_text):
	"""Reference of a file on disk (recording, movie): the path, in field 11, starts with /."""
	f = _u(ref_text).split(u":")
	return len(f) > 10 and f[10].startswith(u"/")


def este_post_radio(service, ref_text):
	"""A radio station for the radio screen: DVB (service type 2 or 0x0A), DAB, or audio-only stream, according
	to the bar classification; not files and recordings on disk (those are played by their player)."""
	if este_fisier(ref_text):
		return False
	return este_radio(service, ref_text)


# ---------------------------------------------------------------- on-screen texts (same in web)

def N_(text):
	"""Marker for xgettext, no effect: text is translated upon use."""
	return text


# "joint stereo" is a type of stereo sound encoding; for humans, it is still stereo.
MODURI_TEXT = {
	"stereo": N_("stereo"),
	"joint_stereo": N_("stereo"),
	"dual": N_("două canale"),
	"mono": N_("mono"),
}


def _numar(x, zecimale=1):
	return (u"%%.%df" % zecimale % x).replace(u".", u",")


def text_nume(d):
	if d.get("nume"):
		return d["nume"]
	rec = d.get("receptie") or {}
	extra = u" ".join(x for x in (rec.get("frecventa"), rec.get("polarizare")) if x)
	return (_t("Post fără nume") + (u", " + extra if extra else u""))


def text_detalii(d):
	"""Provider and list number (satellite has its own row, bottom: text_satelit)."""
	parti = []
	if d.get("furnizor"):
		parti.append(d["furnizor"])
	if d.get("numar"):
		parti.append(_t("canalul %d") % d["numar"])
	return u", ".join(parti)


def text_satelit(d):
	"""Satellite name with position (or cable / terrestrial), written once on the screen."""
	rec = d.get("receptie") or {}
	if rec.get("satelit") or rec.get("pozitie"):
		return rec.get("satelit") or rec.get("pozitie")
	# A station from a location added by an extension: location label (Online), as in the list.
	try:
		from Components.HdsLocuriLista import locCanal
		campuri = _u(d.get("ref") or u"").split(u":")
		loc = locCanal(campuri[10]) if len(campuri) > 10 else None
		return _u(loc.get("eticheta") or u"") if loc else u""
	except Exception:
		return u""


def text_sunet(d):
	"""MP2, 256 kbit/s, 48 kHz, stereo, language ron."""
	s = d.get("sunet") or {}
	parti = []
	if s.get("codec"):
		parti.append(s["codec"])
	if s.get("debit"):
		parti.append((u"%d kbit/s" % s["debit"]) if not s.get("debit_masurat") else (_t("cam %d kbit/s") % s["debit"]))
	if s.get("esantionare"):
		k = s["esantionare"] / 1000.0
		parti.append((u"%d kHz" % k) if k == int(k) else (_numar(k) + u" kHz"))
	if s.get("mod"):
		parti.append(_t(MODURI_TEXT.get(s["mod"], s["mod"])))
	elif s.get("canale"):
		if s.get("lfe") and s["canale"] > 1:
			parti.append(_t("%d.1 canale") % s["canale"])
		else:
			parti.append({1: _t("mono"), 2: _t("stereo")}.get(s["canale"], _t("%d canale") % s["canale"]))
	if s.get("limba"):
		parti.append(_t("limba %s") % s["limba"])
	if s.get("piste", 0) > 1:
		parti.append(_t("%d piste de sunet") % s["piste"])
	return u", ".join(parti)


def text_transponder(d):
	"""11623 MHz, vertical, SR 27500, FEC 3/4 (polarization in words, in the screen language; SR and FEC
	are the abbreviations used everywhere for symbol rate and error correction)."""
	if d.get("adresa"):
		return _t("Sursa: %s") % d["adresa"]
	rec = d.get("receptie") or {}
	parti = []
	if rec.get("frecventa"):
		parti.append(rec["frecventa"])
	pol = rec.get("polarizare_text") or rec.get("polarizare")
	if pol:
		parti.append(pol.lower() if rec.get("polarizare_text") else pol)
	if rec.get("sr"):
		parti.append(u"SR %s" % rec["sr"])
	if rec.get("fec"):
		parti.append(u"FEC %s" % rec["fec"])
	return u", ".join(parti)


def text_semnal(d):
	"""Row next to the SIGNAL and QUALITY bars: "DVB-S2 8PSK, 12.4 dB, free" (percentages are shown by the bars).
	No signal: "no signal"; no tuner (tuning failed, emulator): "no data from tuner". For a DAB+ station / DVB-T2
	program via relay: "Tuner A, DVB-S QPSK, free" (the tuner holding the carrier), and when the controller has not yet
	provided the signal, "no data from tuner" (never "no signal" from the zeros of the channel without a tuner)."""
	rec = d.get("receptie") or {}
	sem = d.get("semnal") or {}
	parti = []
	if sem.get("purtator") and sem.get("tuner"):
		parti.append(_t("Tunerul %s") % sem["tuner"])
	if rec.get("sistem"):
		parti.append(rec["sistem"])
	if sem.get("blocat") is False:
		parti.append(_t("fără semnal"))
	elif sem.get("db"):
		parti.append(u"%s dB" % _numar(sem["db"]))
	if sem.get("procent") is None and sem.get("putere") is None and (rec.get("din_lista") or sem.get("releu")):
		parti.append(_t("fără date de la tuner"))
	if d.get("acces") == "criptat":
		parti.append(_t("criptat"))
	elif d.get("acces") == "fta":
		parti.append(_t("liber"))
	return u", ".join(parti)


def etichete_semnal():
	"""Words for the SIGNAL and QUALITY bars, same as on the TV bar (Converter/HdsCommon, keys "signal" and
	"quality", in uppercase)."""
	C = _C()
	if C is not None:
		try:
			if hasattr(C, "refresh_lang"):
				C.refresh_lang()
			return C.upper(C.tr("signal")), C.upper(C.tr("quality"))
		except Exception:
			pass
	return _t("Semnal").upper(), _t("Calitate").upper()


def procente_semnal(d):
	"""(signal, quality) in percent 0-100, like the TV bars; None where the tuner does not provide the value."""
	sem = d.get("semnal") or {}

	def _p(v):
		try:
			return max(0, min(100, int(v))) if v is not None else None
		except (TypeError, ValueError):
			return None
	return _p(sem.get("putere")), _p(sem.get("calitate", sem.get("procent")))


def semnal_slab(d):
	sem = d.get("semnal") or {}
	return sem.get("blocat") is False or (sem.get("procent") is not None and sem["procent"] < 30)


def ora(t):
	try:
		return time.strftime("%H:%M", time.localtime(int(t)))
	except Exception:
		return u""


def text_ramas(ev):
	if not ev or ev.get("ramas_min", -1) < 0:
		return u""
	m = ev["ramas_min"]
	if m == 1:
		return _t("mai este un minut")
	return _t("mai sunt %d min") % m


def text_urmatoare(ev):
	return u"%s  %s" % (ora(ev["inceput"]), ev["titlu"])


def text_bare(analiza, fel_vizualizator):
	"""Why there are no bars, in a simple sentence; empty when bars are working (on any sound format) or the visualizer is
	off."""
	if fel_vizualizator == "oprit":
		return u""
	stare = (analiza or {}).get("stare")
	if stare in ("bare", "mp2"):
		return u""
	if stare in ("fara-bare", "aac-fara-bare", "necunoscut"):
		return _t("La acest post nu se pot arăta barele.")
	if stare == "fara-date":
		return _t("Barele nu sunt disponibile pe acest post.")
	if stare == "asteapta":
		return _t("Se citește sunetul postului...")
	return u""


def text_bare_detaliu(analiza, fel_vizualizator):
	"""Small row below text_bare. Bars work on any sound format, so nothing more to explain: empty."""
	return u""


# ---------------------------------------------------------------- next station in radio list


def vecin(ref_text, directie, config=None):
	"""Reference of the next station (direction 1) or previous (-1) from the last chosen radio
	list (config.radio.lastroot), skipping separators and folders, with wrap-around. None if not possible."""
	try:
		if config is None:
			from Components.config import config
		from enigma import eServiceReference, eServiceCenter
		radacini = [x for x in config.radio.lastroot.value.split(";") if x.strip()]
		if not radacini:
			return None
		radacina = eServiceReference(radacini[-1])
		lista = eServiceCenter.getInstance().list(radacina)
		if lista is None:
			return None
		ordonat = bool(radacina.flags & eServiceReference.sort1)
		refs = [x for x in (lista.getContent("R", ordonat) or []) if not (x.flags & (eServiceReference.isMarker | eServiceReference.isDirectory))]
	except Exception as e:
		print("[HdsRadio] lista radio: %s" % e)
		return None
	if not refs:
		return None
	cheie = u":".join(_u(ref_text).split(u":")[:10])
	chei = [u":".join(_u(x.toString()).split(u":")[:10]) for x in refs]
	try:
		i = chei.index(cheie)
	except ValueError:
		return refs[0]
	return refs[(i + directie) % len(refs)]
