# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsInformatiiCanal: randurile ecranului Informatii despre canal (Screens/ServiceInfo.py, Meniu > Informatii despre
# sistem > Channel Information, cele patru pagini de pe tastele colorate: Rosu Serviciu, Verde PID-uri, Galben
# Multiplex, Albastru Stare tuner), facute o singura data pentru ecran si pentru pagina web /channel-information
# (HdsWebControl/canal_info_web.py). Aceleasi surse (iServiceInformation al canalului de acum, frontendInfo, datele
# transponderului din lista de canale) si aceeasi formatare (hex si zecimal, MHz, kS/s, procente).
#
# Un rand e (eticheta, valoare, fel[, cifre]): fel TEXT, HEX, DEC, HEX_DEC, ca in ecran; randuriText() le scrie ca
# ServiceInfoListEntry (eticheta cu doua puncte, valoarea formatata) si sare randurile fara valoare (None).
# Ce ramane in ecran, pentru ca probele vechi il pazesc acolo: getReceiverConnectionInfo (legatura emulatorului cu
# receptorul) si randul "Direct pe receptorul %s"; amandoua intra aici ca argumente.
#
# Fisierul nu importa nimic din enigma2 la incarcare: iServiceInformation, centrul de servicii, nimmanager si
# convertorul transponderului se dau ca argumente.
#
# Toate textele aratate trec prin _() (EPG, 0.7.7, asistenta 058499: pe un receptor in slovaca valorile din Multiplex si
# Stare tuner ramaneau in romana): si valorile, nu numai etichetele; sabloanele cu %s se traduc inainte de completare.
# Raman netraduse numai cifrele, unitatile kS/s si %, prescurtarile tehnice (HDR, HDR10, HLG, PLP) si ce vine de la tuner,
# din lista de canale sau de la om (numele, referinta, descrierea tunerului, traduse acolo unde se fac).

TYPE_TEXT = 0
TYPE_VALUE_HEX = 1
TYPE_VALUE_DEC = 2
TYPE_VALUE_HEX_DEC = 3


def randuriFlux(service, ref):
	"""Aceleași măsurători IP ca în bare, pe ecranul canalului și în web."""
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
	"""Valoarea unui rand, ca ServiceInfoListEntry: textul ramane, numerele dupa fel."""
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
	"""[(eticheta cu doua puncte sau "", valoarea text)], ca ServiceInfo.fillList."""
	rez = []
	for item in Labels:
		if item[1] is None:
			continue
		prefix = (item[0] + ":") if item[0] else ""
		rez.append((prefix, formateaza(item[1], item[2], item[3] if len(item) > 3 else 4)))
	return rez


def valoare(info, what):
	"""ServiceInfo.getServiceInfoValue: -2 = text, -1 = N/A; fara info, ""."""
	if info is None:
		return ""
	v = info.getInfo(what)
	if v == -2:
		v = info.getInfoString(what)
	elif v == -1:
		v = _("Not available")
	return v


def furnizor(info, I):
	"""Furnizorul canalului, cu cel facut de scanare din transponder scris pentru om (Components/HdsFurnizori.py)."""
	v = valoare(info, I.sProvider)
	try:
		from Components.HdsFurnizori import aratat_in_informatii
		return aratat_in_informatii(v) if isinstance(v, str) and v else v
	except Exception:
		return v


def textHdr(info, I):
	"""Gama imaginii din flux (evenimentul 17 al decodorului, sGamma): 0 SDR, 1 HDR, 2 HDR10, 3 HLG; "" cand nu se stie."""
	s_gamma = getattr(I, "sGamma", None)
	if info is None or s_gamma is None:
		return ""
	return {0: _("No (SDR)"), 1: "HDR", 2: "HDR10", 3: "HLG"}.get(info.getInfo(s_gamma), "")


def reteaCanalului(refstr):
	"""Ce se stie despre reteaua canalului din scanarile de dinainte (Components/HdsRetele.py): {"retea", "nid", "lcn"}
	sau None (canal din afara retelelor citite, flux, modulul lipsa)."""
	try:
		from Components import HdsRetele
	except ImportError:
		return None
	try:
		return HdsRetele.pentru_ref(refstr)
	except Exception:
		return None


def randuriRetea(refstr, cuNumar=True):
	"""Randurile retelei canalului: "Rețeaua: Cablu Targu Jiu (ID 53)" si, cand operatorul ii da un numar,
	"Numărul operatorului: 23". Nimic pentru un canal fara retea stiuta."""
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
	"""(numele, referinta text) canalului de acum; fara canal, N/A."""
	if ref:
		return ServiceReference(ref).getServiceName(), ref.toString()
	return _("Not available"), _("Not available")


def rezolutie(info, I, width, height):
	"""„1920x1080”, ca pana acum; cu „Rezoluția întreagă în bara canalului” (config.usage.hds_rezolutie_intreaga, OPT1412A,
	forum 531 #8859) si felul (i/p) si cadrele, ca in bara (Converter/HdsInfo._scan / _resolution): „1920x1080i 50”, deci
	la fel pe ecranul Informatii canal si pe pagina web /channel-information. 720 si 2160 mereu p; altfel ce spune placa."""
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
			fps *= 2   # placa da cadre; la intretesut se scriu campurile: 1080i 50
		return text + scan + ((" %d" % ((fps + 500) // 1000)) if fps > 0 else "")
	except Exception:
		return text


def randuriServiciu(info, I, nume, refstr):
	"""Rosu (Serviciu)."""
	aspect = valoare(info, I.sAspect)
	if aspect in (1, 2, 5, 6, 9, 0xA, 0xD, 0xE):
		aspect = _("4:3")
	else:
		aspect = _("16:9")
	width = info and info.getInfo(I.sVideoWidth) or -1
	height = info and info.getInfo(I.sVideoHeight) or -1
	# reteaua din scanare si numarul operatorului, langa furnizor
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
	"""Galben (Multiplex): datele tunerului. 1. cele vii ale redarii; 2. fara tuner_type, transponderul din lista de
	canale (lamedb); 3. rezerva prin informatiile serviciului."""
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
	# unitatea din catalogul enigma2 ("MHz"; in rusa si ucraineana "МГц")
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
	"""Tipul manifestului din calea URL, fara sa expuna adresa sau parametrii ei."""
	from urllib.parse import unquote, urlsplit
	text = str(refstr or "")
	if not text.lower().startswith(("http://", "https://")):
		parti = text.split(":", 10)
		if len(parti) < 11:
			return None
		# Referinta codifica separat URL-ul si titlul; ':' delimiteaza campul.
		text = unquote(parti[10].split(":", 1)[0])
	try:
		url = urlsplit(text)
	except ValueError:
		return None
	if url.scheme.lower() not in ("http", "https"):
		return None
	# Decodam numai calea URI, dupa separarea autoritatii, query-ului si fragmentului.
	cale = unquote(url.path).lower()
	if cale.endswith(".mpd"):
		return _("MPEG-DASH")
	if cale.endswith(".m3u8"):
		return _("HLS")
	return _("HTTP / MPEG-TS Stream")


def randuriTransponder(frontendDataOrg, refstr, rec_info, ConvertToHumanReadable):
	"""Randurile multiplexului (si ale ecranului deschis cu o referinta, din lista de canale)."""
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

	# tunerul folosit
	tuner_num = frontendDataOrg.get("tuner_number")
	if tuner_num is None:
		if ttype == "DVB-S":
			tuner_num = 0
		elif ttype in ("DVB-C", "DVB-T"):
			tuner_num = 1
		else:
			# fara tuner_number si cu alt ttype, chr(65 + None) ar cadea: tunerul 0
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
		# sistemul si PLP-ul spuse de tuner (Tools/Transponder.py: "DVB-T" sau "DVB-T2")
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
		# ATS0312A: tunerele ATSC pe USB (Tools/Transponder.py: modulatia, sistemul si canalul RF)
		Labels.append((_("Tip transmisie"), "ATSC (%s)" % tp.get("system", "ATSC"), TYPE_TEXT))
		Labels.extend(randuriRetea(refstr, cuNumar=False))
		Labels.append((_("Frecvență"), _mhz(tp.get("frequency", 0), False), TYPE_TEXT))
		if tp.get("channel"):
			Labels.append((_("Canal RF"), tp.get("channel"), TYPE_TEXT))
		Labels.append((_("Modulație"), tp.get("modulation", _("Not available")), TYPE_TEXT))
		Labels.append((_("Inversiune"), tp.get("inversion", _("Auto")), TYPE_TEXT))
	# LAN0112A (Lanus, 01.12.2026: 'In questa pagina puoi fare visualizzare Referente 1_19_0_820000_0...'): referinta
	# serviciului si la canalele din satelit, cablu si terestru, ca la canalele de internet de mai sus; pe receptor si in web.
	# Primul rand: pagina are mai multe randuri decat incap (la DVB-S2 12), iar la coada ar fi cerut derularea.
	if refstr:
		Labels.insert(0, (_("Referință serviciu"), refstr, TYPE_TEXT))
	return Labels


def _procent(brut):
	return "%d %%" % (brut * 100 // 65536)


def diagnosticTuner(feinfo, ref=None, nav=None):
	"""Un esantion local, fara cache: LOCK confirma numai sincronizarea RF, nu PMT sau imaginea.
	Identitatea se verifica de o parte si de alta a statisticilor native, citite o singura data.
	NavigationInstance deja incarcat permite si ecranului deschis inainte de zap sa citeasca serviciul curent.
	"""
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
	if nav is not None:
		try:
			curenta = nav.getCurrentlyPlayingServiceReference()
			schimbat = referinta(curenta) != ref_text
			service = nav.getCurrentService()
			feinfo = service.frontendInfo() if service is not None else None
		except Exception:
			feinfo, schimbat = None, True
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
	# Slotul este metadatum nativ, nu un parametru din lista de canale.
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
	elif fara_tuner:
		text = _("Fără tuner DVB pentru serviciul curent")
	else:
		text = {
			"LOCKED": _("Sincronizare RF confirmată") if confirmat else _("Sincronizare RF neconfirmată"),
			"TUNING": _("În curs de acordare..."),
			"FAILED": _("Acordare eșuată"),
			"LOSTLOCK": _("Semnal pierdut"),
			"IDLE": _("Inactiv / În așteptare semnal"),
		}.get(stare, _("Date tuner insuficiente"))
	return {"status": status, "date": prima, "confirmat": confirmat, "stare": text,
		"lock_brut": lock if lock_valid else None, "schimbat": schimbat}


def masuratoareTuner(diagnostic, text):
	"""Pastreaza valoarea bruta; eticheta precizeaza ca nu confirma receptia curenta."""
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
	"""Albastru (Stare tuner). `mod_receptie` = randul "Direct pe receptorul %s" deja facut de apelant (pe receptor)."""
	Labels = []
	if diagnostic is None:
		diagnostic = diagnosticTuner(feinfo, ref)
	if rec_info["is_pc_emu"]:
		if rec_info["is_connected"]:
			Labels.append((_("Conexiune tunere"), _("Conectat prin rețea la receptor (DVB-TR)"), TYPE_TEXT))
			# protocolul HdsTunerRetea nu trimite numele modelului, doar adresa si portul
			Labels.append((_("Receptor fizic"), _("Receptor conectat prin rețea (%s)") % rec_info["receiver_target"], TYPE_TEXT))
			Labels.append((_("Tunere preluate"), ", ".join(rec_info["connected_tuners"]), TYPE_TEXT))

			# tunerul canalului de acum
			frontendData = diagnostic["date"]
			tuner_num = frontendData.get("tuner_number") if frontendData else None
			if tuner_num is None and ref:
				info = centru.info(ref)
				tp = info and info.getInfoObject(ref, I.sTransponderData)
				if tp:
					ttype = tp.get("tuner_type")
					if ttype == "DVB-S":
						tuner_num = 0
					elif ttype in ("DVB-C", "DVB-T"):
						tuner_num = 1
			if tuner_num == 0:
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
			# emulator neconectat la receptor: pasii de conectare
			Labels.append((_("Stare conexiune"), _("Receptor neconectat (Niciun tuner activ)"), TYPE_TEXT))
			Labels.append((_("Mod emulator"), _("Rulare autonomă pe PC (fără preluare tunere)"), TYPE_TEXT))
			Labels.append(("", "-" * 96, TYPE_TEXT))
			Labels.append((_("Cum conectezi"), _("Urmează pașii de mai jos pentru a prelua tunerele receptorului:"), TYPE_TEXT))
			Labels.append((_("Pasul 1 (Găsire)"), _("În fereastra Receptoare din rețea din bara emulatorului, apasă Caută în rețea"), TYPE_TEXT))
			Labels.append(("", "  " + _("(sau apasă Adaugă după IP și introdu adresa receptorului, de ex: 192.168.1.10)"), TYPE_TEXT))
			# numele receptorului: din regulile modelului cand exista, altfel cel al receptorului de azi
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
		# direct pe receptor: numele receptorului (about.getReceiverName, dat de apelant) si descrierile reale ale
		# tunerelor, raportate de driver (nimmanager.getNimDescription)
		Labels.append((_("Mod recepție"), mod_receptie, TYPE_TEXT))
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
