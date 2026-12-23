# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsInformatiiCanal: rows of the Channel Information screen (Screens/ServiceInfo.py, Menu > System Information
# > Channel Information, the four pages on the colored keys: Red Service, Green PIDs, Yellow Multiplex,
# Blue Tuner Status), made once for the screen and for the /channel-information web page
# (HdsWebControl/canal_info_web.py). Same sources (iServiceInformation of the current channel, frontendInfo, transponder
# data from the channel list) and same formatting (hex and decimal, MHz, kS/s, percentages).
#
# A row is (label, value, type[, digits]): type TEXT, HEX, DEC, HEX_DEC, as in the screen; randuriText() writes
# them as ServiceInfoListEntry (label with colon, formatted value) and skips rows without a value (None).
# What remains in the screen, because old probes guard it there: getReceiverConnectionInfo (emulator connection with
# the receiver) and the row "Direct on receiver %s"; both enter here as arguments.
#
# The file imports nothing from enigma2 on load: iServiceInformation, service center, nimmanager, and
# transponder converter are given as arguments.
#
# All displayed texts pass through _() (EPG, 0.7.7, 058499 assistance: on a Slovak receiver, values in Multiplex and Tuner
# Status remained in Romanian): values too, not just labels; templates with %s are translated before completion. Only
# digits, kS/s and % units, technical abbreviations (HDR, HDR10, HLG, PLP), and what comes from the tuner, channel list,
# or user (names, reference, tuner description, translated where they are made) remain untranslated.

TYPE_TEXT = 0
TYPE_VALUE_HEX = 1
TYPE_VALUE_DEC = 2
TYPE_VALUE_HEX_DEC = 3


def randuriFlux(service, ref):
	"""Same IP measurements as in bars, on the channel screen and in web."""
	from types import SimpleNamespace
	from Components.Converter import HdsCommon as C
	r = C.Reader(SimpleNamespace(service=service, serviceref=ref), None)
	f = C.iptv_flux(r)
	if f is None:
		return []
	from Components.HdsIptvRedare import textViteza, textTampon
	buffer = textTampon(f.get("tampon_s"))
	if not buffer and "buffer_pct" in f:
		buffer = "%d%%" % f["buffer_pct"]
	values = ((_("Sursă"), r.ref()["host"]), (_("Viteză"), textViteza(f.get("viteza"))),
		(_("Tampon"), buffer))
	return [(label, value, TYPE_TEXT) for label, value in values if value]


def to_unsigned(x):
	return x & 0xFFFFFFFF


def formateaza(b, valueType=TYPE_TEXT, param=4):
	"""The value of a row, as ServiceInfoListEntry: text remains, numbers according to type."""
	if not isinstance(b, str):
		if valueType == TYPE_VALUE_HEX:
			b = ("0x%0" + str(param) + "x") % to_unsigned(b)
		elif valueType == TYPE_VALUE_DEC:
			b = str(b)
		elif valueType == TYPE_VALUE_HEX_DEC:
			b = ("0x%0" + str(param) + "x (%dd)") % (to_unsigned(b), b)
		else:
			b = str(b)
	return b


def randuriText(Labels):
	"""[(label with colon or "", text value)], as ServiceInfo.fillList."""
	rez = []
	for item in Labels:
		if item[1] is None:
			continue
		prefix = (item[0] + ":") if item[0] else ""
		rez.append((prefix, formateaza(item[1], item[2], item[3] if len(item) > 3 else 4)))
	return rez


def valoare(info, what):
	"""ServiceInfo.getServiceInfoValue: -2 = text, -1 = N/A; without info, ""."""
	if info is None:
		return ""
	v = info.getInfo(what)
	if v == -2:
		v = info.getInfoString(what)
	elif v == -1:
		v = _("Not available")
	return v


def furnizor(info, I):
	"""Channel provider, with the one made by scanning from the transponder written for humans (Components/HdsFurnizori.py)."""
	v = valoare(info, I.sProvider)
	try:
		from Components.HdsFurnizori import aratat_in_informatii
		return aratat_in_informatii(v) if isinstance(v, str) and v else v
	except Exception:
		return v


def textHdr(info, I):
	"""Image range from the stream (decoder event 17, sGamma): 0 SDR, 1 HDR, 2 HDR10, 3 HLG; "" when unknown."""
	s_gamma = getattr(I, "sGamma", None)
	if info is None or s_gamma is None:
		return ""
	return {0: _("No (SDR)"), 1: "HDR", 2: "HDR10", 3: "HLG"}.get(info.getInfo(s_gamma), "")


def reteaCanalului(refstr):
	"""What is known about the channel network from previous scans (Components/HdsRetele.py): {"network", "nid", "lcn"}
	or None (channel outside read networks, stream, missing module)."""
	try:
		from Components import HdsRetele
	except ImportError:
		return None
	try:
		return HdsRetele.pentru_ref(refstr)
	except Exception:
		return None


def randuriRetea(refstr, cuNumar=True):
	"""Channel network rows: "Network: Cablu Targu Jiu (ID 53)" and, when the operator gives it a number,
	"Operator number: 23". Nothing for a channel without a known network."""
	r = reteaCanalului(refstr)
	if r is None:
		return []
	nume = r.get("retea") or ""
	text = (_("%s (ID %d)") % (nume, r["nid"])) if nume else (_("ID %d") % r["nid"])
	rez = [(_("Rețeaua"), text, TYPE_TEXT)]
	if cuNumar and r.get("lcn"):
		rez.append((_("Numărul operatorului"), str(r["lcn"]), TYPE_TEXT))
	return rez


def numeSiReferinta(ref, ServiceReference):
	"""(name, text reference) of the current channel; without channel, N/A."""
	if ref:
		return ServiceReference(ref).getServiceName(), ref.toString()
	return _("Not available"), _("Not available")


def rezolutie(info, I, width, height):
	"""Use the same optional scan type and frame rate as the info bar on TV and web."""
	text = "%dx%d" % (width, height)
	try:
		from Components.config import config
		el = getattr(config.usage, "hds_rezolutie_intreaga", None)
		if el is None or not el.value:
			return text
		prog = info.getInfo(I.sProgressive) if hasattr(I, "sProgressive") else -1
		scan = "p" if (height >= 2000 or 700 <= height <= 740) else {0: "i", 1: "p"}.get(prog, "")
		from Components.Converter.HdsInfo import cadre_miimi
		fps = cadre_miimi(info.getInfo(I.sFrameRate)) if hasattr(I, "sFrameRate") else 0
		if scan == "i" and 0 < fps < 48000:
			fps *= 2   # board gives frames; for interlaced, fields are written: 1080i 50
		return text + scan + ((" %d" % ((fps + 500) // 1000)) if fps > 0 else "")
	except Exception:
		return text


def randuriServiciu(info, I, nume, refstr):
	"""Red (Service)."""
	aspect = valoare(info, I.sAspect)
	if aspect in (1, 2, 5, 6, 9, 0xA, 0xD, 0xE):
		aspect = _("4:3")
	else:
		aspect = _("16:9")
	width = info and info.getInfo(I.sVideoWidth) or -1
	height = info and info.getInfo(I.sVideoHeight) or -1
	# network from scan and operator number, next to provider
	retea = tuple(randuriRetea(refstr))
	if width != -1 and height != -1:
		Labels = ((_("Name"), nume, TYPE_TEXT),
			(_("Provider"), furnizor(info, I), TYPE_TEXT)) + retea + (
			(_("Aspect ratio"), aspect, TYPE_TEXT),
			(_("Resolution"), rezolutie(info, I, width, height), TYPE_TEXT))
		hdr = textHdr(info, I)
		if hdr:
			Labels += ((_("HDR"), hdr, TYPE_TEXT),)
		Labels += ((_("Namespace"), valoare(info, I.sNamespace), TYPE_VALUE_HEX, 8),
			(_("Service reference"), refstr, TYPE_TEXT))
	else:
		Labels = ((_("Name"), nume, TYPE_TEXT),
			(_("Provider"), furnizor(info, I), TYPE_TEXT)) + retea + (
			(_("Aspect ratio"), aspect, TYPE_TEXT),
			(_("Namespace"), valoare(info, I.sNamespace), TYPE_VALUE_HEX, 8),
			(_("Service reference"), refstr, TYPE_TEXT))
	try:
		from Components import HdsDiagnosticAcces
		diagnostic = HdsDiagnosticAcces.text(refstr, _)
		if diagnostic:
			Labels += ((_("Accesul canalului"), diagnostic, TYPE_TEXT),)
	except ImportError:
		pass
	return list(Labels)


def randuriPid(info, I):
	"""Verde (PID-uri)."""
	return [(_("Video PID"), valoare(info, I.sVideoPID), TYPE_VALUE_HEX_DEC, 4),
		(_("Audio PID"), valoare(info, I.sAudioPID), TYPE_VALUE_HEX_DEC, 4),
		(_("PCR PID"), valoare(info, I.sPCRPID), TYPE_VALUE_HEX_DEC, 4),
		(_("PMT PID"), valoare(info, I.sPMTPID), TYPE_VALUE_HEX_DEC, 4),
		(_("TXT PID"), valoare(info, I.sTXTPID), TYPE_VALUE_HEX_DEC, 4),
		(_("TSID"), valoare(info, I.sTSID), TYPE_VALUE_HEX_DEC, 4),
		(_("ONID"), valoare(info, I.sONID), TYPE_VALUE_HEX_DEC, 4),
		(_("SID"), valoare(info, I.sSID), TYPE_VALUE_HEX_DEC, 4)]


def dateFrontend(feinfo, ref, info, centru, I):
	"""Yellow (Multiplex): tuner data. 1. live playback ones; 2. without tuner_type, transponder from channel
	list (lamedb); 3. fallback via service information."""
	frontendData = None
	if feinfo:
		try:
			frontendData = feinfo.getAll(True)
		except Exception:
			frontendData = None
	if (not frontendData or not frontendData.get("tuner_type")) and ref:
		info_ref = centru.info(ref)
		if info_ref:
			try:
				tp_data = info_ref.getInfoObject(ref, I.sTransponderData)
				if tp_data:
					frontendData = tp_data
			except Exception:
				pass
	if (not frontendData or not frontendData.get("tuner_type")) and info:
		try:
			tp_data = info.getInfoObject(I.sTransponderData)
			if tp_data:
				frontendData = tp_data
		except Exception:
			pass
	return frontendData


def _mhz(freq, satelit):
	# unit from enigma2 catalog ("MHz"; in Russian and Ukrainian "МГц")
	if satelit:
		if freq > 1000000:
			return "%d %s" % (freq // 1000, _("MHz"))
		if freq > 0:
			return "%d %s" % (freq, _("MHz"))
		return _("Not available")
	if freq > 1000000:
		return "%d %s" % (freq // 1000000, _("MHz"))
	if freq > 1000:
		return "%d %s" % (freq // 1000, _("MHz"))
	if freq > 0:
		return "%d %s" % (freq, _("MHz"))
	return _("Not available")


def _ksps(sr):
	if sr > 100000:
		return "%d kS/s" % (sr // 1000)
	if sr > 0:
		return "%d kS/s" % sr
	return _("Not available")


def protocolFlux(refstr):
	"""Manifest type from URL path, without exposing its address or parameters."""
	from urllib.parse import unquote, urlsplit
	text = str(refstr or "")
	if not text.lower().startswith(("http://", "https://")):
		parti = text.split(":", 10)
		if len(parti) < 11:
			return None
		# Reference encodes URL and title separately; ':' delimits the field.
		text = unquote(parti[10].split(":", 1)[0])
	try:
		url = urlsplit(text)
	except ValueError:
		return None
	if url.scheme.lower() not in ("http", "https"):
		return None
	# We decode only the URI path, after separating authority, query, and fragment.
	cale = unquote(url.path).lower()
	if cale.endswith(".mpd"):
		return _("MPEG-DASH")
	if cale.endswith(".m3u8"):
		return _("HLS")
	return _("HTTP / MPEG-TS Stream")


def randuriTransponder(frontendDataOrg, refstr, rec_info, ConvertToHumanReadable):
	"""Multiplex rows (and of the screen opened with a reference, from the channel list)."""
	Labels = []
	if not frontendDataOrg or not frontendDataOrg.get("tuner_type"):
		protocol = protocolFlux(refstr)
		if protocol or refstr.startswith("4097:") or "://" in refstr:
			Labels.append((_("Tip transmisiune"), _("IPTV / Flux Rețea IP"), TYPE_TEXT))
			Labels.append((_("Protocol"), protocol or _("HTTP / MPEG-TS Stream"), TYPE_TEXT))
			Labels.append((_("Decodare"), _("Redare software prin decodor intern"), TYPE_TEXT))
			Labels.append((_("Referință serviciu"), refstr, TYPE_TEXT))
		else:
			Labels.append((_("Stare multiplex"), _("Parametrii de transponder nu sunt disponibili"), TYPE_TEXT))
			if rec_info["is_pc_emu"] and not rec_info["is_connected"]:
				Labels.append(("", _("Conectează emulatorul la receptor (vezi tasta Albastră) pentru recepție DVB."), TYPE_TEXT))
		return Labels

	tp = ConvertToHumanReadable(frontendDataOrg)
	ttype = frontendDataOrg.get("tuner_type", "")

	# tuner used
	tuner_num = frontendDataOrg.get("tuner_number")
	if tuner_num is None:
		if ttype == "DVB-S":
			tuner_num = 0
		elif ttype in ("DVB-C", "DVB-T"):
			tuner_num = 1
		else:
			# without tuner_number and with another ttype, chr(65 + None) would fail: tuner 0
			tuner_num = 0

	if rec_info["is_pc_emu"]:
		if rec_info["is_connected"]:
			tuner_desc = _("Tuner %s (Receptor %s prin rețea)") % (chr(65 + tuner_num), rec_info["receiver_target"])
		else:
			tuner_desc = _("Tuner %s virtual (Receptor neconectat)") % chr(65 + tuner_num)
	else:
		tuner_desc = _("Tuner %s hardware intern") % chr(65 + tuner_num)
	Labels.append((_("Tuner recepție"), tuner_desc, TYPE_TEXT))

	if ttype == "DVB-S":
		system_str = tp.get("system", "DVB-S")
		Labels.append((_("Tip transmisie"), _("Satelit (%s)") % system_str, TYPE_TEXT))
		Labels.append((_("Satelit / Poziție"), tp.get("orbital_position", _("Not available")), TYPE_TEXT))
		Labels.extend(randuriRetea(refstr, cuNumar=False))
		Labels.append((_("Frecvență"), _mhz(tp.get("frequency", 0), True), TYPE_TEXT))
		Labels.append((_("Rată simboluri (SR)"), _ksps(tp.get("symbol_rate", 0)), TYPE_TEXT))
		Labels.append((_("Polarizare"), tp.get("polarization", _("Not available")), TYPE_TEXT))
		Labels.append((_("Modulație"), tp.get("modulation", _("Not available")), TYPE_TEXT))
		Labels.append((_("FEC"), tp.get("fec_inner", _("Not available")), TYPE_TEXT))
		Labels.append((_("Inversiune"), tp.get("inversion", _("Auto")), TYPE_TEXT))
		if system_str == "DVB-S2":
			if "rolloff" in tp:
				Labels.append((_("Roll-off"), str(tp.get("rolloff")), TYPE_TEXT))
			if "pilot" in tp:
				Labels.append((_("Pilot"), str(tp.get("pilot")), TYPE_TEXT))
	elif ttype == "DVB-C":
		Labels.append((_("Tip transmisie"), _("Cablu digital (DVB-C)"), TYPE_TEXT))
		Labels.extend(randuriRetea(refstr, cuNumar=False))
		Labels.append((_("Frecvență"), _mhz(tp.get("frequency", 0), False), TYPE_TEXT))
		Labels.append((_("Rată simboluri (SR)"), _ksps(tp.get("symbol_rate", 0)), TYPE_TEXT))
		Labels.append((_("Modulație"), tp.get("modulation", _("Not available")), TYPE_TEXT))
		Labels.append((_("FEC"), tp.get("fec_inner", _("Not available")), TYPE_TEXT))
		Labels.append((_("Inversiune"), tp.get("inversion", _("Auto")), TYPE_TEXT))
	elif ttype == "DVB-T":
		# system and PLP stated by tuner (Tools/Transponder.py: "DVB-T" or "DVB-T2")
		sistem = tp.get("system", "DVB-T")
		Labels.append((_("Tip transmisie"), _("Terestru digital (%s)") % sistem, TYPE_TEXT))
		Labels.extend(randuriRetea(refstr, cuNumar=False))
		Labels.append((_("Frecvență"), _mhz(tp.get("frequency", 0), False), TYPE_TEXT))
		if sistem == "DVB-T2":
			Labels.append(("PLP", tp.get("plp_id", _("Auto")), TYPE_TEXT))
		Labels.append((_("Lățime bandă"), tp.get("bandwidth", _("Not available")), TYPE_TEXT))
		Labels.append((_("Constelație"), tp.get("constellation", _("Not available")), TYPE_TEXT))
		Labels.append((_("Mod transmisie"), tp.get("transmission_mode", _("Not available")), TYPE_TEXT))
		Labels.append((_("Interval gardă"), tp.get("guard_interval", _("Not available")), TYPE_TEXT))
		Labels.append((_("Code rate HP"), tp.get("code_rate_hp", _("Not available")), TYPE_TEXT))
		Labels.append((_("Code rate LP"), tp.get("code_rate_lp", _("Not available")), TYPE_TEXT))
		Labels.append((_("Inversiune"), tp.get("inversion", _("Auto")), TYPE_TEXT))
	elif ttype == "ATSC":
		# ATS0312A: USB ATSC tuners (Tools/Transponder.py: modulation, system, and RF channel)
		Labels.append((_("Tip transmisie"), "ATSC (%s)" % tp.get("system", "ATSC"), TYPE_TEXT))
		Labels.extend(randuriRetea(refstr, cuNumar=False))
		Labels.append((_("Frecvență"), _mhz(tp.get("frequency", 0), False), TYPE_TEXT))
		if tp.get("channel"):
			Labels.append((_("Canal RF"), tp.get("channel"), TYPE_TEXT))
		Labels.append((_("Modulație"), tp.get("modulation", _("Not available")), TYPE_TEXT))
		Labels.append((_("Inversiune"), tp.get("inversion", _("Auto")), TYPE_TEXT))
	# LAN0112A (Lanus, 01.12.2026: 'In questa pagina puoi fare visualizzare Referente 1_19_0_820000_0...'): service
	# reference also for satellite, cable, and terrestrial channels, as for the internet channels above; on receiver and in web.
	# First row: the page has more rows than fit (at DVB-S2 12), and at the end it would have requested scrolling.
	if refstr:
		Labels.insert(0, (_("Referință serviciu"), refstr, TYPE_TEXT))
	return Labels


def _procent(brut):
	return "%d %%" % (brut * 100 // 65536)


def _referintaRedata(service, ref_text):
	"""Navigation may retain the requested DVB channel while the player uses a relay URL."""
	if service is not None:
		try:
			from enigma import iServiceInformation
			return service.info().getInfoString(iServiceInformation.sServiceref) or ref_text
		except Exception:
			pass
	return ref_text


def diagnosticTuner(feinfo, ref=None, nav=None):
	"""Read RF status once between identity checks. Lock does not imply decoded video."""
	if nav is None:
		import sys
		nav = getattr(sys.modules.get("NavigationInstance"), "instance", None)

	def referinta(r):
		return r.toString() if r is not None else ""

	def date(functie):
		try:
			d = functie()
			return dict(d) if isinstance(d, dict) else {}
		except Exception:
			return {}

	schimbat = False
	ref_text = referinta(ref)
	service = None
	if nav is not None:
		try:
			curenta = nav.getCurrentlyPlayingServiceReference()
			schimbat = referinta(curenta) != ref_text
			service = nav.getCurrentService()
		except Exception:
			feinfo, schimbat = None, True
	redat = _referintaRedata(service, ref_text)
	sursa = rec = None
	if "//127.0.0.1" in redat or "//localhost" in redat.lower():
		from Hds.DabT2 import server8001
		sursa = server8001.ref_releu(redat)
	if sursa:
		# The outer namespace is offset by one. Only the URL contains the original DVB key.
		schimbat = schimbat or not server8001.aceeasi_sursa_releu(ref_text, sursa)
		rec = None if schimbat else server8001.inregistrare_releu(sursa)
	if sursa or nav is not None:
		furnizor = rec if sursa else service
		try:
			feinfo = furnizor.frontendInfo() if furnizor is not None else None
		except Exception:
			feinfo = None
	prima = date(lambda: feinfo.getFrontendData()) if feinfo is not None else {}
	status = date(lambda: feinfo.getFrontendStatus()) if feinfo is not None else {}
	ultima = date(lambda: feinfo.getFrontendData()) if feinfo is not None else {}
	identitate = ("tuner_number", "tuner_type")
	schimbat = schimbat or any(prima.get(k) != ultima.get(k) for k in identitate)
	if nav is not None:
		try:
			schimbat = schimbat or referinta(nav.getCurrentlyPlayingServiceReference()) != ref_text
		except Exception:
			schimbat = True
	if sursa:
		schimbat = (schimbat or server8001.inregistrare_releu(sursa) is not rec
			or _referintaRedata(service, ref_text) != redat)
		if schimbat:
			prima, status = {}, {}
	# Only native metadata identifies a slot.
	slot = prima.get("tuner_number")
	are_identitate = isinstance(slot, int) and not isinstance(slot, bool) and slot >= 0
	stare = status.get("tuner_state")
	lock = status.get("tuner_locked")
	lock_valid = isinstance(lock, (int, bool)) and lock in (0, 1)
	confirmat = bool(ref_text and not schimbat and are_identitate and stare == "LOCKED" and lock_valid and lock == 1)
	fara_tuner = not status and not prima and not ultima and bool(ref_text) and (
		protocolFlux(ref_text) is not None or not ref_text.startswith("1:"))
	if schimbat:
		text = _("Serviciul sau tunerul s-a schimbat în timpul citirii")
	elif fara_tuner and not sursa:
		text = _("Fără tuner DVB pentru serviciul curent")
	else:
		text = {
			"LOCKED": _("Sincronizare RF confirmată") if confirmat else _("Sincronizare RF neconfirmată"),
			"TUNING": _("În curs de acordare..."),
			"FAILED": _("Acordare eșuată"),
			"LOSTLOCK": _("Semnal pierdut"),
			"IDLE": _("Inactiv / În așteptare semnal"),
		}.get(stare, _("Date tuner insuficiente"))
	return {"status": status, "date": prima, "confirmat": confirmat, "stare": text, "releu": bool(sursa),
		"lock_brut": lock if lock_valid else None, "schimbat": schimbat}


def masuratoareTuner(diagnostic, text):
	"""Keeps raw value; label specifies it does not confirm current reception."""
	return text if diagnostic["confirmat"] else _("%s (neconfirmat)") % text


def randuriDiagnosticTuner(diagnostic, cu_db=False):
	status = diagnostic["status"]
	Labels = [(_("Sincronizare (Lock)"), _("DA (LOCK)") if diagnostic["confirmat"] else _("Neconfirmată"), TYPE_TEXT),
		(_("Stare acordare"), diagnostic["stare"], TYPE_TEXT)]
	if not diagnostic["confirmat"] and diagnostic["lock_brut"] is not None:
		Labels.append((_("Lock brut (neconfirmat)"), str(diagnostic["lock_brut"] * 1), TYPE_TEXT))
	for eticheta, cheie in ((_("Calitate semnal (SNR)"), "tuner_signal_quality"),
			(_("Nivel semnal (AGC)"), "tuner_signal_power"), (_("Rată erori (BER)"), "tuner_bit_error_rate")):
		brut = status.get(cheie)
		if not isinstance(brut, int) or brut < 0:
			text = _("Not available")
		else:
			text = str(brut) if cheie == "tuner_bit_error_rate" else _procent(brut)
			db = status.get("tuner_signal_quality_db")
			if cu_db and cheie == "tuner_signal_quality" and isinstance(db, int) and db != 0x12345678:
				text = "%s (%.2f dB)" % (text, db / 100.0)
			text = masuratoareTuner(diagnostic, text)
		Labels.append((eticheta, text, TYPE_TEXT))
	return Labels


def randuriTuner(rec_info, feinfo, ref, centru, I, nimmanager, mod_receptie, diagnostic=None):
	"""Blue (Tuner status). `mod_receptie` = "Direct on receiver %s" row already made by caller (on receiver)."""
	Labels = []
	if diagnostic is None:
		diagnostic = diagnosticTuner(feinfo, ref)
	tuner_releu = None
	if diagnostic.get("releu"):
		slot = diagnostic["date"].get("tuner_number")
		tuner_releu = (_("Tuner %s de pe receptor") % chr(65 + slot)
			if type(slot) is int and 0 <= slot < 26 else _("Not available"))
	if rec_info["is_pc_emu"]:
		if rec_info["is_connected"]:
			Labels.append((_("Conexiune tunere"), _("Conectat prin rețea la receptor (DVB-TR)"), TYPE_TEXT))
			# HdsTunerRetea protocol does not send model name, only address and port
			Labels.append((_("Receptor fizic"), _("Receptor conectat prin rețea (%s)") % rec_info["receiver_target"], TYPE_TEXT))
			Labels.append((_("Tunere preluate"), ", ".join(rec_info["connected_tuners"]), TYPE_TEXT))

			# current channel's tuner
			frontendData = diagnostic["date"]
			tuner_num = frontendData.get("tuner_number") if frontendData else None
			if tuner_releu is None and tuner_num is None and ref:
				info = centru.info(ref)
				tp = info and info.getInfoObject(ref, I.sTransponderData)
				if tp:
					ttype = tp.get("tuner_type")
					if ttype == "DVB-S":
						tuner_num = 0
					elif ttype in ("DVB-C", "DVB-T"):
						tuner_num = 1
			if tuner_releu is not None:
				canal_tuner = tuner_releu
			elif tuner_num == 0:
				canal_tuner = _("Tuner A Satelit DVB-S2X (Slot 0 pe receptor)")
			elif tuner_num == 1:
				canal_tuner = _("Tuner B Cablu DVB-C (Slot 1 pe receptor)")
			elif tuner_num is not None:
				canal_tuner = _("Tuner %s de pe receptor") % chr(65 + tuner_num)
			else:
				canal_tuner = _("Tuner DVB virtual / Redare IPTV")
			Labels.append((_("Tuner canal curent"), canal_tuner, TYPE_TEXT))
			Labels.append(("", "", TYPE_TEXT))
			Labels.append((_("Telemetrie semnal"), _("Semnal recepționat live de la tunerul receptorului:"), TYPE_TEXT))

			Labels.extend(randuriDiagnosticTuner(diagnostic, cu_db=True))
		else:
			# emulator not connected to receiver: connection steps
			Labels.append((_("Stare conexiune"), _("Receptor neconectat (Niciun tuner activ)"), TYPE_TEXT))
			Labels.append((_("Mod emulator"), _("Rulare autonomă pe PC (fără preluare tunere)"), TYPE_TEXT))
			Labels.append(("", "-" * 96, TYPE_TEXT))
			Labels.append((_("Cum conectezi"), _("Urmează pașii de mai jos pentru a prelua tunerele receptorului:"), TYPE_TEXT))
			Labels.append((_("Pasul 1 (Găsire)"), _("În fereastra Receptoare din rețea din bara emulatorului, apasă Caută în rețea"), TYPE_TEXT))
			Labels.append(("", "  " + _("(sau apasă Adaugă după IP și introdu adresa receptorului, de ex: 192.168.1.10)"), TYPE_TEXT))
			# receiver name: from model rules when existing, otherwise today's receiver name
			try:
				from Components.About import about
				nume_receptor = about.valoareDinReguli("machinebuild") or "viper4kv20"
			except Exception:
				nume_receptor = "viper4kv20"
			Labels.append((_("Pasul 2 (Listă)"), _("Receptorul %s va apărea în tabel cu starea Cere împerechere") % nume_receptor, TYPE_TEXT))
			Labels.append((_("Pasul 3 (Împerechere)"), _("Dă clic pe rândul receptorului din listă, apoi apasă butonul Împerechează"), TYPE_TEXT))
			Labels.append((_("Pasul 4 (Cod PIN)"), _("Pe ecranul televizorului va apărea un cod PIN de 6 cifre. Scrie PIN-ul pe PC și apasă OK"), TYPE_TEXT))
			Labels.append((_("Pasul 5 (Tunere)"), _("Apasă Alege tunerele și bifează: Tuner A (Satelit DVB-S2X) și/sau Tuner B (Cablu DVB-C)"), TYPE_TEXT))
			Labels.append((_("Pasul 6 (Pornire)"), _("Apasă Folosește în emulator. Tunerele receptorului vor fi conectate instantaneu prin rețea."), TYPE_TEXT))
	else:
		# direct on receiver: receiver name (about.getReceiverName, given by caller) and real tuner descriptions,
		# reported by driver (nimmanager.getNimDescription)
		Labels.append((_("Mod recepție"), mod_receptie, TYPE_TEXT))
		if tuner_releu is not None:
			Labels.append((_("Tuner canal curent"), tuner_releu, TYPE_TEXT))
		nume_sloturi = [_("Tuner A"), _("Tuner B"), _("Tuner C"), _("Tuner D")]
		for idx in range(min(nimmanager.getSlotCount(), len(nume_sloturi))):
			try:
				descriere = nimmanager.getNimDescription(idx)
			except Exception:
				descriere = ""
			if descriere:
				Labels.append((nume_sloturi[idx], descriere, TYPE_TEXT))
		Labels.extend(randuriDiagnosticTuner(diagnostic))
	return Labels
