# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# HDS-BRAND: skin HDSatelit, Monea Software for HD Satelit, 2026
# Skin converter HDSatelit (hdsatelit.com): technical data of the played service.
# Source: session.CurrentService. Argument: "Type", "Type,option" or "Label,key[,Upper]".
# Time types (Remaining, Elapsed, Duration) have source session.Event_Now.
# List of types and examples: CONTRACT-CONVERTOR.md.
#
# No timer: recalculated only at service events that matter for that type.
# The only exception is time types: a timer of their own, created at first
# display, started only while visible, with a wake-up at minute change. The
# constructor and all properties do not throw exceptions.
from __future__ import absolute_import

from Components.Converter.Converter import Converter
from Components.Converter.Poll import Poll
from Components.Element import cached

try:
	from enigma import iPlayableService
except Exception:
	iPlayableService = None

try:
	from Components.Converter import HdsCommon as C
except Exception as _e:
	C = None
	print("[HdsInfo] HdsCommon lipseste: %s" % _e)

EV_ALL = 1      # evStart, evEnd: everything
EV_INFO = 2     # evUpdatedInfo: PMT, transponder, piste
EV_VIDEO = 4    # video changes
EV_HBB = 8      # HbbTV
EV_START = 16   # evStart only (language)
EV_EPG = 32     # evUpdatedEventInfo: current and following program
EV_NAME = 64    # Late SDT update without a new service or program.


def _event_bits():
	bits = {}
	if iPlayableService is None:
		return bits
	table = (
		("evStart", EV_ALL | EV_INFO | EV_VIDEO | EV_HBB | EV_START),
		("evEnd", EV_ALL | EV_INFO | EV_VIDEO | EV_HBB),
		("evUpdatedInfo", EV_INFO | EV_VIDEO | EV_HBB),
		("evVideoSizeChanged", EV_VIDEO),
		("evVideoFramerateChanged", EV_VIDEO),
		("evVideoProgressiveChanged", EV_VIDEO),
		("evVideoGammaChanged", EV_VIDEO),
		("evHBBTVInfo", EV_HBB),
		("evUpdatedEventInfo", EV_EPG),
		("evServiceNameChanged", EV_NAME),
	)
	for name, b in table:
		try:
			ev = getattr(iPlayableService, name, None)
		except Exception:
			ev = None
		if ev is not None:
			bits[ev] = bits.get(ev, 0) | b
	return bits


_EVBITS = _event_bits()


# Python values only, for synchronous notifications of the same page.
# The 0 ms clock finishes the snapshot before the next GUI turn.
_citiri_pagina = {}
_ceas_pagina = [None]
_eveniment_pagina = [None]
_MAX_CITIRI_PAGINA = 16
_UN_LOT = (1,)


def golesteCitiriPagina():
	_citiri_pagina.clear()
	_eveniment_pagina[0] = None


def invalideazaCitiriPagina(what):
	"""A new event/refresh also invalidates the non-event snapshot of the page."""
	if _eveniment_pagina[0] is not what:
		_citiri_pagina.clear()
		_eveniment_pagina[0] = what


def cititorPagina(source, what=None):
	"""Prefer a synchronous page reader. Only Python values may span GUI calls."""
	if what is not None:
		if _eveniment_pagina[0] is not what:
			invalideazaCitiriPagina(what)
		# VIT2212A: outside a page notification there is no batch to ask for: ~120 readings at every event of a service
		if not getattr(C, "_page_lots", _UN_LOT)[0]:
			return C.event_reader(source, what)
	batch = getattr(C, "page_reader", None)
	if batch is not None:
		reader = batch(source, what)
		if reader is not None:
			return reader
	if what is not None:
		return C.Reader(source, what)
	try:
		from threading import current_thread, main_thread
		from weakref import ref
		from Components.config import config
		if current_thread() is not main_thread():
			return C.Reader(source, None)
		cheie = (ref(source), C.page_active(), C.page_valid(), C.page_hidden(1),
			getattr(C, "_pages", {}).get("t0"), config.skin.primary_skin.value)
		ceas = _ceas_pagina[0]
		if ceas is None:
			from enigma import eTimer
			ceas = eTimer()
			ceas.callback.append(golesteCitiriPagina)
			_ceas_pagina[0] = ceas
		if not _citiri_pagina:
			ceas.start(0, True)
		f = _citiri_pagina.get(cheie)
		r = C.Reader(source, None)
		if f is None:
			if len(_citiri_pagina) >= _MAX_CITIRI_PAGINA:
				golesteCitiriPagina()
			_citiri_pagina[cheie] = r.f
		else:
			r.f = f
		return r
	except (ImportError, AttributeError, TypeError):
		return C.Reader(source, None)


def _cam_events():
	"""Events that matter for CAM: value -> name."""
	names = {}
	if iPlayableService is None:
		return names
	for name in ("evStart", "evEnd", "evVideoSizeChanged"):
		try:
			ev = getattr(iPlayableService, name, None)
		except Exception:
			ev = None
		if ev is not None:
			names[ev] = name
	return names


_CAMEV = _cam_events()


def _pagina_ascunsa(page):
	"""Page `page` is not visible: it is not the active one or the page screen is hidden (HdsCommon.page_hidden); with an older
	HdsCommon, only the active page."""
	if not page:
		return False
	# VIT2112A: the state is read directly (what page_hidden reads): ~830 questions at one channel change, three calls each
	try:
		pages = C._pages
	except AttributeError:
		ascunsa = getattr(C, "page_hidden", None)
		return ascunsa(page) if ascunsa is not None else C.page_active() != page
	return not pages["shown"] or pages["active"] != page


# ---------------------------------------------------------------- evEnd postponed for channel number The
# number from the channel list (numar_in_lista) reads the bouquet, tens of ms on the receiver. On a channel change
# evEnd (old service) and evStart (new one) come in the same call (Navigation.playService), before the decoder starts,
# and the screen is not drawn between them: the number calculated at evEnd is never seen. That is why converters
# that use it leave evEnd on a 0 ms timer (after the call finished and the decoder started); if another event (evStart)
# came in the meantime, evEnd is no longer sent. Without evStart (service stop), the widget receives evEnd
# as before, at the next loop step.
try:
	_EV_END = iPlayableService.evEnd if iPlayableService is not None else None
except Exception:
	_EV_END = None

_amanate = {}               # id(converter) -> (converter, the postponed evEnd what, reader stopped)
_ceas_amanare = [None]


class _InfoOprita(object):
	"""Instead of service information from evEnd: name only, as text."""

	def __init__(self, nume):
		self._nume = nume

	def getName(self):
		return self._nume


class _CititorOprit(object):
	"""What the number and name from the evEnd service need, read on the spot (cheap) and kept only as Python text: an
	enigma2 object kept until the clock would keep the old service (and its decoder) alive past the start of the new one.
	The number itself (bouquet reading) is found only at the clock, if still needed."""

	def __init__(self, r):
		self.source = r.source
		self.f = {}
		self._info = None
		self._sref = u""
		i = r.info()
		if i is not None:
			try:
				nume = i.getName()
			except Exception:
				nume = u""
			self._info = _InfoOprita(nume)
			self._sref = r.sref()

	def info(self):
		return self._info

	def sref(self):
		return self._sref

	def _memo(self, key, fn):
		f = self.f
		if key in f:
			return f[key]
		try:
			v = fn()
		except Exception as e:
			if C is not None:
				C.log_once(key, e)
			v = None
		f[key] = v
		return v


def _amana_end(conv, what):
	"""Put the converter's evEnd on the 0 ms clock, with service values taken now. False (and nothing delayed) when
	the enigma2 clock does not exist or values cannot be taken."""
	if C is None:
		return False
	ceas = _ceas_amanare[0]
	if ceas is None:
		try:
			from enigma import eTimer
			ceas = eTimer()
			ceas.callback.append(_la_ceas_amanare)
		except Exception:
			return False
		_ceas_amanare[0] = ceas
	try:
		r = C.Reader(conv.source, what)
		# same reader stopped for all converters of the same evEnd (the number is found only once)
		cititor = r._memo("cititor_oprit", lambda: _CititorOprit(r))
		if cititor is None:
			return False
		_amanate[id(conv)] = (conv, what, cititor)
		ceas.start(0, True)
	except Exception as e:
		_amanate.pop(id(conv), None)
		if C is not None:
			C.log_once("evEnd amanat", e)
		return False
	return True


def _renunta_end(conv):
	_amanate.pop(id(conv), None)


def _la_ceas_amanare():
	lista = list(_amanate.values())
	_amanate.clear()
	for conv, what, cititor in lista:
		try:
			conv._trimite_amanat(what, cititor)
		except Exception as e:
			if C is not None:
				C.log_once("evEnd amanat", e)


# ---------------------------------------------------------------- image size on internet streams (0.7.5, IPV) On IPTV
# channels the bar sometimes shows the resolution of the previous channel, and the status page (read later) the correct one (Gpiupiu,
# Vu+ Uno4K SE, 801 forum #2514): a stream player can respond at startup with the size left in the decoder by the old channel and no
# longer announces the new size (evVideoSizeChanged). As hdsmarime::ia from lib/service/servicemp3.cpp: size read at evStart on a
# stream is "of the previous channel"; until it changes (or PAZA_ACEEASI steps in a row, a channel of the same size) the bar shows
# no resolution. Then the size is re-read at PAZA_PAS_MS at most PAZA_MAX steps: a change is sent as evVideoSizeChanged through the
# source (session.CurrentService), so all converters linked to it receive it. DVB and files remain untouched.
PAZA_PAS_MS = 1000
PAZA_ACEEASI = 4
PAZA_MAX = 30

try:
	_EV_START = iPlayableService.evStart if iPlayableService is not None else None
	_EV_MARIME = iPlayableService.evVideoSizeChanged if iPlayableService is not None else None
except Exception:
	_EV_START = _EV_MARIME = None


class _PazaMarime(object):
	def __init__(self):
		self.ref = None         # watched stream (reference as text), None when there is none
		self.x0 = self.y0 = -1  # size read at evStart: of the previous channel, until proven otherwise
		self.acceptat = True
		self.pasi = 0
		self.ultima = None
		self.sursa = None
		self.ceas = None
		self._what = None

	def la_start(self, sursa, what):
		"""evStart (only once per event, regardless of how many converters receive it)."""
		if what is self._what:
			return
		C.refresh_lang()
		self._what = what
		self.opreste()
		try:
			r = C.Reader(sursa, what)
			if r.kind() != "ip":
				return
			self.ref = r.sref()
			self.x0, self.y0 = r.geti("sVideoWidth"), r.geti("sVideoHeight")
		except Exception as e:
			C.log_once("paza marime", e)
			self.ref = None
			return
		# nothing kept in the decoder: any size coming afterwards is of the stream
		self.acceptat = self.x0 <= 0 or self.y0 <= 0
		self.ultima = (self.x0, self.y0)
		self.pasi = 0
		self.sursa = sursa
		self._porneste()

	def _porneste(self):
		ceas = self.ceas
		if ceas is None:
			try:
				from enigma import eTimer
				ceas = eTimer()
				ceas.callback.append(self.la_ceas)
			except Exception:
				return
			self.ceas = ceas
		ceas.start(PAZA_PAS_MS, False)

	def opreste(self):
		self.ref = None
		self.sursa = None
		self.acceptat = True
		if self.ceas is not None:
			self.ceas.stop()

	def marime(self, r):
		"""(width, height) to show; (-1, -1) while the current stream size is still that of the previous channel."""
		w, h = r.geti("sVideoWidth"), r.geti("sVideoHeight")
		if self.acceptat or self.ref is None:
			return w, h
		if (w, h) != (self.x0, self.y0) or r.sref() != self.ref:
			if r.sref() == self.ref:
				self.acceptat = True
			return w, h
		return -1, -1

	def la_ceas(self):
		sursa = self.sursa
		if sursa is None or self.ref is None:
			self.opreste()
			return
		self.pasi += 1
		try:
			r = C.Reader(sursa, None)
			if r.sref() != self.ref:
				self.opreste()
				return
			acum = (r.geti("sVideoWidth"), r.geti("sVideoHeight"))
		except Exception as e:
			C.log_once("paza marime", e)
			self.opreste()
			return
		schimbat = acum != self.ultima
		self.ultima = acum
		if not self.acceptat and acum[0] > 0 and acum[1] > 0 and (acum != (self.x0, self.y0) or self.pasi >= PAZA_ACEEASI):
			self.acceptat = True
			schimbat = True
		if self.pasi >= PAZA_MAX:
			self.ceas.stop()
		if schimbat and _EV_MARIME is not None:
			try:
				sursa.changed((sursa.CHANGED_SPECIFIC, _EV_MARIME))
			except Exception as e:
				C.log_once("paza marime", e)


_PAZA = _PazaMarime()


M_BASE = EV_ALL | EV_INFO
M_VIDEO = M_BASE | EV_VIDEO
M_HBB = M_BASE | EV_HBB
M_EPG = M_BASE | EV_EPG

# name -> (method, is boolean, event mask)
TYPES = {
	"TechLeft": ("_tech_left", False, M_BASE),
	"BarLeft": ("_bar_left", False, M_BASE),
	"TechRight": ("_tech_right", False, M_VIDEO),
	"Satellite": ("_satellite", False, M_BASE),
	# internet channels (Components/HdsIptvAdrese.py): IsIptv = the played channel is internet-based; IptvStare = the row with stream status
	"IsIptv": ("_is_iptv", True, M_BASE),
	"IptvStare": ("_iptv_stare", False, M_VIDEO),
	# network read at scan (Components/HdsRetele.py, only on HDSatelit image; otherwise empty): its name and ID ("Cablu
	# Targu Jiu · NID 53") and the channel number given by the operator ("23"); TechLeft,...,Retea puts the network name in
	# place of the word "Cablu" for cable
	"Network": ("_network", False, M_BASE),
	"Lcn": ("_lcn", False, M_BASE),
	"OrbitalPosition": ("_orbital", False, M_BASE),
	"Frequency": ("_frequency", False, M_BASE),
	"Polarization": ("_polarization", False, M_BASE),
	"SymbolRate": ("_symbol_rate", False, M_BASE),
	"Fec": ("_fec", False, M_BASE),
	"Modulation": ("_modulation", False, M_BASE),
	"SrFec": ("_sr_fec", False, M_BASE),
	"System": ("_system", False, M_BASE),
	"MisPls": ("_mis_pls", False, M_BASE),
	"Rolloff": ("_rolloff", False, M_BASE),
	"ReceptionType": ("_reception_type", False, M_BASE),
	"ReceptionName": ("_reception_name", False, M_BASE),
	"Video": ("_video", False, M_VIDEO),
	"VideoCodec": ("_video_codec", False, M_VIDEO),
	# 0.8.0 (FX1): the codec under the resolution label of the channel bar, only with "Codecul video în bara canalului"
	"VideoCodecBar": ("_video_codec_bar", False, M_VIDEO),
	"ResolutionBar": ("_resolution_bar", False, M_VIDEO),
	"Resolution": ("_resolution", False, M_VIDEO),
	"Format": ("_format", False, M_VIDEO),
	"Audio": ("_audio", False, M_BASE),
	"AudioCodec": ("_audio_codec", False, M_BASE),
	"AudioLanguage": ("_audio_language", False, M_BASE),
	"Tracks": ("_tracks", False, M_BASE),
	"Bitrate": ("_bitrate", False, M_BASE),
	"Ids": ("_ids", False, M_BASE),
	"Pids": ("_pids", False, M_BASE),
	"PcrPmt": ("_pcr_pmt", False, M_BASE),
	"Access": ("_access", False, M_BASE),
	"Caids": ("_caids", False, M_BASE),
	"TxtHbbtv": ("_txt_hbbtv", False, M_HBB),
	"Provider": ("_provider", False, M_BASE),
	# InfoBar / SecondInfoBar header: instead of ServiceName Reference and render="ChannelNumber"
	"Reference": ("_reference", False, EV_ALL),
	"ChannelNumber": ("_channel_number", False, EV_ALL),
	# service name (as ServiceName); Name,IfNumber = only when the channel has a number in the list (name stays after the number),
	# Name,IfNoNumber = only when it does not (name stays in place of the number, without empty space on the left)
	"Name": ("_name", False, EV_ALL | EV_NAME),
	"HasService": ("_has_service", True, M_BASE),
	# a recording is running now (REC sign of the Classic bar): re-read at the start and stop of recordings
	"IsRecording": ("_is_recording", True, 0),
	"IsCrypted": ("_is_crypted", True, M_BASE),
	"IsFta": ("_is_fta", True, M_BASE),
	"IsSD": ("_is_sd", True, M_VIDEO),
	"IsHD": ("_is_hd", True, M_VIDEO),
	"IsFHD": ("_is_fhd", True, M_VIDEO),
	"IsUHD": ("_is_uhd", True, M_VIDEO),
	"IsHDAny": ("_is_hd_any", True, M_VIDEO),
	"IsHDR": ("_is_hdr", True, M_VIDEO),
	"Is169": ("_is_169", True, M_VIDEO),
	"Is43": ("_is_43", True, M_VIDEO),
	"Is51": ("_is_51", True, M_BASE),
	"HasTxt": ("_has_txt", True, M_BASE),
	"HasSub": ("_has_sub", True, M_BASE),
	"HasHbbtv": ("_has_hbbtv", True, M_HBB),
	# HbbTV red sign: application to start at RED in the AIT of the played channel and setting turned on (only on HDSatelit
	# image, HdsCommon.hbbtv_rosu); on other images always false
	"HbbtvRosu": ("_hbbtv_rosu", True, M_HBB),
	# RED legend in the bar: "HbbTV" when RED opens the channel application, otherwise user assignment or "Record"
	"RedKeyText": ("_red_key_text", False, M_HBB),
	"HasTracks": ("_has_tracks", True, M_BASE),
	"IsRadio": ("_is_radio", True, M_BASE),
	"IsStream": ("_is_stream", True, M_BASE),
	# DVB-I (Components/HdsDvbIDate): the channel also has an internet variant (or is the DVB-I channel itself);
	# the channel is currently running via internet (DVB-I bouquet or automatic switch to internet) and text for the signal
	# location ("via internet" and network status); on other images always false / empty
	"HasDvbI": ("_has_dvbi", True, M_BASE),
	"ViaInternet": ("_via_internet", True, M_BASE),
	"DvbIText": ("_dvbi_text", False, M_BASE),
	"ViaInternetText": ("_via_internet_text", False, M_BASE),
	"ViaInternetNet": ("_via_internet_net", False, M_BASE),
	"IsFile": ("_is_file", True, M_BASE),
	"IsDvbS": ("_is_dvbs", True, M_BASE),
	"IsDvbC": ("_is_dvbc", True, M_BASE),
	"IsDvbT": ("_is_dvbt", True, M_BASE),
	"IsT2mi": ("_is_t2mi", True, M_BASE),
	"IsDab": ("_is_dab", True, M_BASE),
	# extended technical page: transponder (satellite, cable, terrestrial)
	"Bandwidth": ("_bandwidth", False, M_BASE),
	"Constellation": ("_constellation", False, M_BASE),
	"CodeRate": ("_code_rate", False, M_BASE),
	"GuardInterval": ("_guard_interval", False, M_BASE),
	"TransmissionMode": ("_transmission_mode", False, M_BASE),
	"Hierarchy": ("_hierarchy", False, M_BASE),
	"Plp": ("_plp", False, M_BASE),
	"Inversion": ("_inversion", False, M_BASE),
	"RolloffPilot": ("_rolloff_pilot", False, M_BASE),
	"T2mi": ("_t2mi", False, M_BASE),
	"TerrChannel": ("_terr_channel", False, M_BASE),
	"IsDvbT2": ("_is_dvbt2", True, M_BASE),
	"IsDvbS2": ("_is_dvbs2", True, M_BASE),
	"IsCableAnnexC": ("_is_cable_annex_c", True, M_BASE),
	# extended technical page: service, PIDs, access (without data from the access module)
	"Sid": ("_sid", False, M_BASE),
	"TsidOnid": ("_tsid_onid", False, M_BASE),
	"Namespace": ("_namespace", False, M_BASE),
	"ServiceType": ("_service_type", False, M_VIDEO),
	"PidPmt": ("_pid_pmt", False, M_BASE),
	"PidPcr": ("_pid_pcr", False, M_BASE),
	"PidVideo": ("_pid_video", False, M_BASE),
	"PidTxt": ("_pid_txt", False, M_BASE),
	"PidAudioAll": ("_pid_audio_all", False, M_BASE),
	"PidSubAll": ("_pid_sub_all", False, M_BASE),
	"CaRow": ("_ca_row", False, M_BASE),
	"CaMore": ("_ca_more", False, M_BASE),
	# extended technical page: tracks
	"AudioTrack": ("_audio_track", False, M_BASE),
	"AudioTrackOn": ("_audio_track_on", True, M_BASE),
	"AudioMore": ("_audio_more", False, M_BASE),
	"SubTrack": ("_sub_track", False, M_BASE),
	"SubTrackOn": ("_sub_track_on", True, M_BASE),
	"SubMore": ("_sub_more", False, M_BASE),
	# page 3 with cursor (interactive display): row n in the scrolled window of the column, with the number
	# of visible rows as the second argument (`SelAudio,3,11,P3`); SelRow,a3 / s3 / x3 = cursor is on that row
	"SelAudio": ("_sel_audio", False, M_BASE),
	"SelAudioOn": ("_sel_audio_on", True, M_BASE),
	"SelSub": ("_sel_sub", False, M_BASE),
	"SelSubOn": ("_sel_sub_on", True, M_BASE),
	"SelRow": ("_sel_row", True, M_BASE),
	"SelExtra": ("_sel_extra", False, M_BASE),
	"SelMore": ("_sel_more", False, M_BASE),
	"HbbtvRow": ("_hbbtv_row", False, M_HBB),
	# page 3: audio output for the running track (Components/HdsSunet.stare, only on HDSatelit image; on other
	# images empty text): "Sound: AC3, sent unchanged to the TV", then why and, upon sending, the volume
	"SoundState": ("_sound_state", False, M_BASE),
	"SoundWhy": ("_sound_why", False, M_BASE),
	# pages (automatic rotation, driven by HdsSignal PageTick): changes only on page change
	"Page": ("_page_on", True, 0),
	"PageDot": ("_page_dot", True, 0),
	"PageDotOn": ("_page_dot_on", True, 0),
	"PageDots": ("_page_dots", False, 0),
	"PageTitle": ("_page_title", False, EV_START),
	# page 2: antenna and tuner (settings read, never written; without angles and coordinates)
	"TunerFull": ("_tuner_full", False, M_BASE),
	"NimConfigMode": ("_nim_config_mode", False, M_BASE),
	"Diseqc": ("_diseqc", False, M_BASE),
	"Lnb": ("_lnb", False, M_BASE),
	"LnbBand": ("_lnb_band", False, M_BASE),
	"RotorMode": ("_rotor_mode", False, M_BASE),
	"HasRotor": ("_has_rotor", True, M_BASE),
	"Antenna5V": ("_antenna_5v", False, M_BASE),
	# page 5: channel guide, navigable. Right list: EpgRow,<n>,<visible rows> (text of row n in the scrolled
	# window), EpgRowOn,<n> (cursor), EpgRowNow,<n> (current program), EpgRowRec / EpgRowZap,<n> (recording
	# / switching timer), EpgMore ("1-8 / 42"), EpgHasList. Left: selected program (EpgSelWhen,
	# EpgSelTitle, EpgSelTimes with genre and age only when they exist, EpgSelShort, EpgSelLong). Band:
	# EpgKey,<color> (key text, only where the key works)
	"EpgRow": ("_epg_row", False, M_EPG),
	"EpgRowOn": ("_epg_row_on", True, M_EPG),
	"EpgRowNow": ("_epg_row_now", True, M_EPG),
	"EpgRowRec": ("_epg_row_rec", True, M_EPG),
	"EpgRowZap": ("_epg_row_zap", True, M_EPG),
	"EpgMore": ("_epg_more", False, M_EPG),
	"EpgHasList": ("_epg_has_list", True, M_EPG),
	"EpgSelWhen": ("_epg_sel_when", False, M_EPG),
	"EpgSelTitle": ("_epg_sel_title", False, M_EPG),
	"EpgSelTimes": ("_epg_sel_times", False, M_EPG),
	"EpgSelShort": ("_epg_sel_short", False, M_EPG),
	"EpgSelLong": ("_epg_sel_long", False, M_EPG),
	"EpgKey": ("_epg_key", False, M_EPG),
	# help rows of the guide (page 5) and CAID list (page 4): what arrows and OK do now
	"EpgHelp": ("_epg_help", False, M_EPG),
	"CaHelp": ("_ca_help", False, M_BASE),
	# previous page 5 (remain for other screens and skins): current and following program
	"EventTitle": ("_event_title", False, M_EPG),
	"EventTimes": ("_event_times_text", False, M_EPG),
	"EventShort": ("_event_short", False, M_EPG),
	"EventLong": ("_event_long", False, M_EPG),
	"Genre": ("_genre", False, M_EPG),
	"Rating": ("_rating", False, M_EPG),
	"NextEvent": ("_next_event", False, M_EPG),
	"HasEpg": ("_has_epg", True, M_EPG),
	# page 6: receiver (read only once)
	"BoxName": ("_box_name", False, EV_START),
	"ImageName": ("_image_name", False, EV_START),
	"Chipset": ("_chipset", False, EV_START),
	# number of cores on its row (Label,cnt_cores,...,IfValue=Cores), when Chipset has NoCores
	"Cores": ("_cores", False, EV_START),
	# board has cpufreq (processor frequency): for FREQUENCY label with IfValue=HasCpuFreq
	"HasCpuFreq": ("_has_cpu_freq", True, EV_START),
	"HasTemp": ("_has_temp", True, EV_START),
	# processor column on page 6 (Components/HdsProcesor, only on HDSatelit image): labels are written only when
	# the field has a value (IfValue=HasCpuMod ...); HasProcesor = at least one
	"HasCpuMod": ("_has_cpu_mod", True, EV_START),
	"HasCpuVolt": ("_has_cpu_volt", True, EV_START),
	"HasCpuTrepte": ("_has_cpu_trepte", True, EV_START),
	"HasProcesor": ("_has_procesor", True, EV_START),
	# CAM that decodes: CI module name from the slot or "Others" (without data from decoding programs)
	"CamName": ("_cam_name", False, M_VIDEO),
	"HasCam": ("_has_cam", True, M_VIDEO),
	# time, with source session.Event_Now (sends CHANGED_ALL on events)
	"Remaining": ("_remaining", False, EV_ALL),
	"Elapsed": ("_elapsed", False, EV_ALL),
	"Duration": ("_duration", False, EV_ALL),
}

# types with timer (text changes with the minute) MI9
# (0.7.6): and bitrate (Bitrate, and TechRight on radio), as long as enigma2 measures it on DVB (BITRATE_PAS_S)
TIMED = ("_remaining", "_elapsed", "_tech_left", "_bar_left", "_iptv_stare", "_bitrate", "_tech_right")

# Flag,<x>: label flag_<x> when condition is true, otherwise "" (on
# an old image a Label placed after ConditionalShowHide does not work, so the text comes pre-filtered)
FLAGS = {
	"txt": "_has_txt", "sub": "_has_sub", "hbbtv": "_has_hbbtv", "51": "_is_51", "169": "_is_169",
	"hdr": "_is_hdr", "sd": "_is_sd", "hd": "_is_hd", "fhd": "_is_fhd", "uhd": "_is_uhd",
	"crypt": "_is_crypted", "fta": "_is_fta", "radio": "_is_radio", "t2mi": "_is_t2mi", "dab": "_is_dab",
	"cam": "_has_cam", "rec": "_is_recording",
}

# types that track CI status and decoded image
CAM_FNS = ("_cam_name", "_has_cam")

DVB_KINDS = ("s", "c", "t", "a")
EMPTY = ("", False)


class _Tick(Poll):
	"""Timer of a time type. Not linked to the source; notifies the converter that created it."""
	CHANGED_POLL = 4

	def __init__(self, owner):
		Poll.__init__(self)
		self._owner = owner

	def changed(self, what):
		o = self._owner
		if o is not None:
			o._on_tick()


# codec names with hyphen in the sound reason, written without break space
SUNET_NERUPT = ((u"E-AC-3", u"EAC3"), (u"E-AC3", u"EAC3"), (u"AC-3", u"AC3"), (u"HE-AAC", u"HE\u00a0AAC"),
	(u"DTS-HD", u"DTS\u00a0HD"))


def _nerupt(text):
	"""Codec names without break space: eLabel breaks the line even after the hyphen ("E-" / "AC3"), and skin fonts do not
	have the non-breaking hyphen (U+2011)."""
	for a, b in SUNET_NERUPT:
		text = text.replace(a, b)
	return text


# ---------------------------------------------------------------- channel number from channel list

# flags from eServiceReference: folders (bouquets) and markers do not receive a number in the list
REF_DOSAR = 1
REF_MARCAJ = 64
# isNumberedMarker: numbered sign ("-" row placed by Fast Scan in place of an unused number) is counted, as in OE-Alliance
REF_SEMN_NUMEROTAT = 256
# at most this many entries read from a bouquet; beyond them the number is no longer searched
MAX_NUMARATE = 5000
# short name signs from DVB name (EN 300 468), as Python text or left as UTF-8 bytes
SEMNE_NUME_SCURT = (u"\xc2\x86", u"\xc2\x87", u"\x86", u"\x87")


def _flags(text):
	"""flags of a reference written as text ("type:flags:..."), 0 if they cannot be read."""
	try:
		return int(text.split(":", 2)[1])
	except Exception:
		return 0


def _cale(ref):
	try:
		return ref.getPath() or ""
	except Exception:
		return ""


def _retele():
	"""Components/HdsRetele.py (networks read at scan, channel numbers given by operator), or None (other image,
	skin used without it)."""
	try:
		from Components import HdsRetele
		return HdsRetele
	except ImportError:
		return None


def numar_in_retea(cale, sref):
	"""Operator number of service `sref` (text) when the list with path `cale` is its network list (in operator
	number order): number (> 0), 0 (a network list, but without a number for the service) or None (another
	list)."""
	R = _retele()
	if R is None:
		return None
	cheie = R.retea_din_cale(cale)
	if cheie is None:
		return None
	info = R.pentru_ref(sref)
	if info is not None and info.get("cheie_retea") == cheie and info.get("lcn"):
		return int(info["lcn"])
	return 0


def este_buchet(ref):
	"""The list has numbers only in a bouquet (condition from ChannelSelection.setRoot): the path has FROM BOUQUET, it is
	not the bouquet list ("bouquets.tv" / "bouquets.radio") and the reference is a folder. Satellites, All, Providers: none."""
	if ref is None:
		return False
	cale = _cale(ref)
	try:
		dosar = bool(ref.flags & REF_DOSAR)
	except Exception:
		dosar = False
	return dosar and "FROM BOUQUET" in cale and 'FROM BOUQUET "bouquets.' not in cale


def _continut(centru, ref, fel="CS"):
	"""List entries given by ref, in list order, read with getContent(type): "C" references to compare,
	"S" references as text (each a list of strings), "CS" pairs (reference to compare, reference as text); []
	if not possible. Each call makes a new list (a list from eServiceCenter is read only once)."""
	lista = centru.list(ref)
	if lista is None:
		return []
	return lista.getContent(fel, False) or []


def _se_numara(flags):
	"""The entry has a number in the list: a channel, or a numbered sign (as in OE-Alliance); folders and other markers do not."""
	return not flags & (REF_DOSAR | REF_MARCAJ) or bool(flags & REF_SEMN_NUMEROTAT)


def _canale(texte):
	"""How many numbers (channels and numbered signs; no folders and markers) are among the references as text."""
	return len([1 for s in texte[:MAX_NUMARATE] if _se_numara(_flags(s))])


def _deplasare(centru, buchet, fa_ref):
	"""With "More bouquets": how many channels the bouquets before it have (like ChannelSelection.getBouquetNumOffset, but on
	the TV or radio bouquet list, after the bouquet); with a single bouquet: 0."""
	try:
		from Components.config import config
		if getattr(config.usage, "alternative_number_mode", None) and config.usage.alternative_number_mode.value:
			return 0
		if not config.usage.multibouquet.value:
			return 0
	except Exception:
		return 0
	global _VERSIUNE_DEPLASARE
	versiune = _versiune_numerotarii()
	if versiune is not None and versiune != _VERSIUNE_DEPLASARE:
		_DEPLASARE.clear()
		_VERSIUNE_DEPLASARE = versiune
	cale = _cale(buchet)
	fel = (2, "radio") if '.radio"' in cale else (1, "tv")
	radacina = fa_ref('1:7:%d:0:0:0:0:0:0:0:FROM BOUQUET "bouquets.%s" ORDER BY bouquet' % fel)
	import time
	t0 = time.time()
	v = _DEPLASARE.get(cale)
	if v is not None and 0 <= t0 - v[0] < DEPLASARE_TINE_S:
		return v[1]
	n = 0
	citite = [0]
	gasit = [False]
	try:
		for s in _continut(centru, radacina, "S"):
			if not _flags(s) & REF_DOSAR:
				continue
			b = fa_ref(s)
			cb = _cale(b)
			if cb == cale:
				gasit[0] = True
				return n
			n += _canale_buchet(centru, b, cb, citite)
		return 0
	finally:
		_DEPLASARE[cale] = (time.time(), n if gasit[0] else 0)
		ms = int((time.time() - t0) * 1000)
		if ms >= 200 or citite[0]:
			print("[HdsInfo] AS238 deplasare %d ms, buchete citite %d, deplasarea %d" % (ms, citite[0], n))


# AS238 (Lanus, 170 of bouquets, ~25.000 of entries): _scrolling read all bouquets before the current one at every
# zap (5-7 s on the main thread, at every internet channel retry). The number of channels of a bouquet is remembered
# by its file date and size; it is read again only when the file has changed. The scrolling itself is kept
# for DEPLASARE_TINE_S seconds (a zap requests it several times, from each element of the bar).
DEPLASARE_TINE_S = 60
_DEPLASARE = {}
_NUMAR_BUCHET = {}
_FISIER_BUCHET = None
_NUMAR_BUCHET_NATIV = {}
_VERSIUNE_DEPLASARE = None
MAX_BUCHETE_MEMORATE = 512


def _versiune_numerotarii():
	"""Version of bouquets in memory, without importing the list or reading files."""
	import sys
	modul = sys.modules.get("Screens.ChannelSelection")
	functie = getattr(modul, "hds_stare_numerotare_la_zi", None)
	if functie is not None:
		return (functie, getattr(functie, "versiune", 0))
	return None


def _fisier_buchet(cale):
	global _FISIER_BUCHET
	if _FISIER_BUCHET is None:
		import re
		_FISIER_BUCHET = re.compile(r'FROM BOUQUET "([^"/]+)"')
	m = _FISIER_BUCHET.search(cale or "")
	return "/etc/enigma2/" + m.group(1) if m else None


def _canale_buchet(centru, b, cb, citite=None):
	versiune = _versiune_numerotarii()
	if versiune is not None:
		v = _NUMAR_BUCHET_NATIV.get(cb)
		if v is not None and v[0] == versiune:
			return v[1]
		try:
			from enigma import hdsNumarCanale
			n = hdsNumarCanale(b, MAX_NUMARATE)
		except Exception:
			n = -1
		if n >= 0:
			if cb not in _NUMAR_BUCHET_NATIV and len(_NUMAR_BUCHET_NATIV) >= MAX_BUCHETE_MEMORATE:
				_NUMAR_BUCHET_NATIV.pop(next(iter(_NUMAR_BUCHET_NATIV)))
			_NUMAR_BUCHET_NATIV[cb] = (versiune, n)
			if citite is not None:
				citite[0] += 1
			return n
	fisier = _fisier_buchet(cb)
	semn = None
	if fisier:
		try:
			import os
			st = os.stat(fisier)
			semn = (st.st_mtime, st.st_size)
		except Exception:
			semn = None
	if semn is not None:
		v = _NUMAR_BUCHET.get(cb)
		if v is not None and v[0] == semn:
			return v[1]
	try:
		from enigma import hdsNumarCanale
		n = hdsNumarCanale(b, MAX_NUMARATE)
	except Exception:
		n = -1
	if n < 0:
		n = _canale(_continut(centru, b, "S"))
	if citite is not None:
		citite[0] += 1
	if semn is not None:
		_NUMAR_BUCHET[cb] = (semn, n)
	return n


def _numar_in_buchet(centru, buchet, cheie, fa_ref, ref=None):
	"""Bouquet scrolling + channel position `cheie` (reference to compare `ref`) among its channels (1, 2,
	...), or 0.

	When the list knows how to count itself (hdsChannelNumber, in the image's enigma2), the position comes from there, without any
	Python string: 0 = not among the numbered channels, -1 = list does not know how to count (then the reading below, on a new
	list, since the first one was consumed; same on an exception). Otherwise (other images) first only the references to
	compare (getContent "C": one string per entry, without tuples): when the channel is not in the bouquet, as is the case for
	every TV zap with the radio list's remembered bouquet, the answer is 0 without another read and without traversal (the traversal
	below would have nothing to match). When it is, the texts (getContent "S", same order) provide the count, as before; if the
	two reads do not have the same length, the pairs are read again in one piece."""
	lista = centru.list(buchet)
	if lista is None:
		return 0
	numara = getattr(lista, "hdsChannelNumber", None) if ref is not None else None
	if numara is not None:
		try:
			n = numara(ref, MAX_NUMARATE)
		except Exception:
			n = -1
		if n == 0:
			return 0
		if n > 0:
			return _deplasare(centru, buchet, fa_ref) + n
		lista = centru.list(buchet)
		if lista is None:
			return 0
	comparate = lista.getContent("C", False) or []
	if cheie not in comparate:
		return 0
	texte = _continut(centru, buchet, "S")
	intrari = zip(comparate, texte) if len(texte) == len(comparate) else _continut(centru, buchet, "CS")
	n = 0
	for i, (c, s) in enumerate(intrari):
		if i >= MAX_NUMARATE:
			return 0
		if not _se_numara(_flags(s)):
			continue
		n += 1
		if c == cheie:
			return _deplasare(centru, buchet, fa_ref) + n
	return 0


def _capat(locul, fa_ref):
	"""List at the end of the remembered path (config.tv.lastroot / config.radio.lastroot, references separated by ';')."""
	cale = [x for x in (locul or "").split(";") if x]
	return fa_ref(cale[-1]) if cale else None


def _radacini(fa_ref):
	"""Lists from which the played service can be started, in order: another channel list opened now (radio list), root of the
	bar's TV list (or, while it doesn't have a root yet, as after starting on the last channel, its remembered position), then
	the remembered position of the radio list (when the radio list is closed)."""
	try:
		from Screens.InfoBar import InfoBar
		from Components.config import config
	except ImportError:
		return []
	bara = InfoBar.instance
	if bara is None:
		return []
	lista_tv = getattr(bara, "servicelist", None)
	try:
		alta = bara.session.current_dialog
	except Exception:
		alta = None
	out = []
	r = None
	if alta is not None and alta is not lista_tv and hasattr(alta, "servicePathRadio") and hasattr(alta, "getRoot"):
		r = alta.getRoot()
		out.append(r)
	radio_deschis = r is not None
	r = lista_tv.getRoot() if lista_tv is not None else None
	out.append(r if r is not None else _capat(config.tv.lastroot.value, fa_ref))
	# A temporary list (transponder, search, all channels) does not change
	# the channel number from the bouquet it started from.
	if r is not None and not este_buchet(r):
		buchet = _capat(config.tv.lastroot.value, fa_ref)
		if buchet is not None and este_buchet(buchet):
			out.append(buchet)
	if not radio_deschis:
		out.append(_capat(config.radio.lastroot.value, fa_ref))
	return [x for x in out if x is not None]


def numar_in_lista(sref):
	"""Number of service `sref` (eServiceReference or text) in the channel list it started from, as in the list:
	bouquet offset + position among channels (folders and markers are not counted). 0 when the list is not a bouquet
	(Satellites, All, Providers) or the service is not in it. For enigma2 without number in reference (getChannelNum);
	never an exception."""
	try:
		from enigma import eServiceCenter, eServiceReference
	except ImportError:
		return 0
	if not sref:
		return 0
	try:
		radacini = _radacini(eServiceReference)
		if not radacini:
			return 0
		ref = sref
		if not hasattr(ref, "toCompareString"):
			ref = eServiceReference(sref if isinstance(sref, str) else sref.encode("utf-8"))  # Python 2: bytes
		compara = getattr(ref, "toCompareString", None)
		if compara is None:
			return 0
		cheie = compara()
		centru = eServiceCenter.getInstance()
		vazute = set()
		for radacina in radacini:
			cale = _cale(radacina)
			if cale in vazute:
				continue
			# list of a network (operator cable): number given by the operator, as in the list
			n = numar_in_retea(cale, ref.toString())
			if n is not None:
				vazute.add(cale)
				if n > 0:
					return n
				continue
			if not este_buchet(radacina):
				continue
			vazute.add(cale)
			n = _numar_in_buchet(centru, radacina, cheie, eServiceReference, ref)
			if n > 0:
				return n
	except Exception as e:
		if C is not None:
			C.log_once("numar_in_lista", e)
	return 0


def numar_canal(source, sref):
	"""Use the list position for local numbering. The source reference carries a global number.
	At evStart the navigation reference can still point to the previous service."""
	try:
		from Components.config import config
		usage = config.usage
		local = usage.alternative_number_mode.value or not usage.multibouquet.value
	except (ImportError, AttributeError):
		local = False
	if local:
		return numar_in_lista(sref)
	ref = getattr(source, "serviceref", None)
	fn = getattr(ref, "getChannelNum", None)
	if fn is not None:
		try:
			n = int(fn() or 0)
		except Exception:
			n = 0
		# Unnumbered references still fall back to the list.
		if n > 0:
			return n
	return numar_in_lista(sref)


def nume_curat(nume):
	"""Service name without short name signs (as ServiceName)."""
	t = C.u(nume)
	for s in SEMNE_NUME_SCURT:
		t = t.replace(s, u"")
	return t


def _nume_serviciu(info):
	"""Name from the played service information (iServiceInformation.getName), cleaned; empty if it cannot be read."""
	try:
		citeste = getattr(info, "getName", None)
		return nume_curat(citeste()) if citeste is not None else u""
	except Exception:
		return u""


def cadre_miimi(v):
	"""sFrameRate brought to thousandths of frames per second (25000 = 25 frames/s); 0 when unknown.

	Until the first driver rate event, the decoder (lib/dvb/decoder.cpp, readMpegProc) reads /proc/stb/vmpeg/0/framerate
	as %x, even though the file is decimal: 25000 becomes 0x25000 = 151552 (on the "576i 152" bar). Above 120 fps,
	a value whose hex representation contains only digits is read back as decimal if it results in a plausible
	rate (20-120 fps); other values over 120 fps are not displayed. Some images provide full frames (25), not
	thousandths."""
	try:
		v = int(v)
	except (TypeError, ValueError):
		return 0
	if v <= 0:
		return 0
	if v < 1000:
		return v * 1000
	if v > 120000:
		h = "%x" % v
		if h.isdigit() and 20000 <= int(h) <= 120000:
			return int(h)
		return 0
	return v


# On an internet channel, there is no signal or quality: instead, the server response and speed are shown (Converter/HdsSignal.py).
def N_(text):
	"""Marker for xgettext, no effect."""
	return text


ETICHETE_IPTV = {"signal": N_("Ping"), "quality": N_("Debit"), "ber": N_("Tampon")}
SEMN_IPTV = "8897/tv/"
IPTV_PAS_S = 2
# MI9 (0.7.6, NEW TODO BRT 15.11 11:41): bitrate measured by enigma2 on DVB channels (iServiceInformation sVideoBitrate /
# sAudioBitrate, kbit/s; the demux counter starts at the first query, returns -1 until the first measurement, and stops itself after
# 5 s without queries). As long as the widget is visible, we query it once per second; when hidden, the clock stops (doSuspend),
# and so does the counter. On an enigma2 without these keys (is None), it remains as it was: sTagBitrate, without a clock.
BITRATE_PAS_S = 1


class HdsInfo(Converter):
	def __init__(self, arg):
		Converter.__init__(self, arg)
		self._fn = None
		self._isbool = False
		self._mask = 0
		self._label = None
		self._upper = False
		self._opts = ()
		self._flag = None
		self._val = None
		self._what = None
		self._gen = -1
		self._tick = None
		self._due = None
		self._primed = set()
		self._page = 0
		self._filters = ()
		self._cam = False
		self._ifvalue = None
		self._fit = None
		self._amana = False
		self._cititor = None
		try:
			self._setup(arg)
		except Exception as e:
			self._fn = None
			self._label = None
			if C is not None:
				C.log_once("init %r" % (arg,), e)
		# Number in the channel list: evEnd postponed (see _amana_end); only without filters (OnS, ...), which would also read
		# other service data.
		self._amana = not self._filters and (self._fn == "_channel_number" or (self._fn == "_name" and
			("IfNumber" in self._opts or "IfNoNumber" in self._opts)))
		self._setare_numar = None
		self._setare_bitrate = None
		self._setare_codec = None
		self._setare_rezolutie = None
		# Settings can change from the web while the current service stays on screen.
		if "Short" in self._opts and self._fn in (
				"_tech_right", "_video", "_resolution", "_bar_left", "_tech_left", "_iptv_stare"):
			try:
				from Components.config import config
				self._setare_rezolutie = config.usage.hds_rezolutie_intreaga
				self._setare_rezolutie.addNotifier(self._numarSchimbat, initial_call=False)
			except (ImportError, AttributeError):
				pass
		if self._fn == "_video_codec_bar" or (self._fn == "_tech_right" and "CodecBar" in self._opts):
			try:
				from Components.config import config
				self._setare_codec = config.usage.hds_codec_bara
				self._setare_codec.addNotifier(self._numarSchimbat, initial_call=False)
			except (ImportError, AttributeError):
				pass
		if self._fn == "_resolution_bar":
			try:
				from Components.config import config
				self._setare_rezolutie_bara = config.usage.hds_rezolutie_bara
				self._setare_rezolutie_bara.addNotifier(self._numarSchimbat, initial_call=False)
			except (ImportError, AttributeError):
				pass
		self._bitrate_visible = False
		if self._fn == "_bitrate" and "FirstBar" in self._opts:
			try:
				from Components.config import config
				self._setare_bitrate = config.usage.hds_bara_bitrate
				self._setare_bitrate.addNotifier(self._bitrateSchimbat, initial_call=False)
			except (ImportError, AttributeError):
				pass
		if "Infobar" in self._opts:
			try:
				from Components.config import config
				self._setare_numar = config.usage.hds_bara_numar
				self._setare_numar.addNotifier(self._numarSchimbat, initial_call=False)
			except (ImportError, AttributeError):
				pass

	def _numarSchimbat(self, cfg):
		self.changed((self.CHANGED_ALL,))

	def _bitrateSchimbat(self, cfg):
		self.changed((self.CHANGED_ALL,))

	def _setup(self, arg):
		if C is None:
			return
		parts = [p.strip() for p in str(arg or "").split(",")]
		name = parts[0] if parts else ""
		self._opts = tuple(parts[1:])
		C.refresh_lang()
		# P<n>: text is empty while page n is not visible; OnS/OnC/OnT/OnDvb/OnIp: only for that reception type.
		self._page, self._filters = C.parse_page_filters(parts[2:] if name == "Label" else parts[1:])
		# Fit=<font>:<size>:<width>: is read, but the text remains whole (a line that does not fit scrolls,
		# lib/gui/elabel.h).
		if hasattr(C, "parse_fit"):
			self._fit = C.parse_fit(parts[1:])
		if self._page:
			C.page_subscribe(self, self._page)
		if name == "Label":
			self._label = parts[1] if len(parts) > 1 else ""
			self._upper = "Upper" in parts[2:]
			if self._filters or self._label in ETICHETE_IPTV:
				self._mask = M_VIDEO if self._label in ETICHETE_IPTV else M_BASE
			# IfValue=<Type>: label is written only when the named type provides text (or is true) for the played service.
			for p in parts[2:]:
				if p.startswith("IfValue="):
					spec = TYPES.get(p[8:])
					if spec is not None:
						self._ifvalue = spec[0]
						self._mask |= spec[2]
			return
		if name in ("Page", "PageDot", "PageDotOn", "PageDots", "PageTitle"):
			n = 0
			if name == "Page":
				try:
					n = int(parts[1])
				except Exception:
					n = 0
				n = n if n in C.PAGES else 0
			if n or name != "Page":
				C.page_subscribe(self, n)
		if name == "Flag":
			x = parts[1] if len(parts) > 1 else ""
			cond = FLAGS.get(x)
			if cond is None:
				print("[HdsInfo] Flag necunoscut: %r" % (arg,))
				return
			self._flag = (cond, "flag_" + x)
			self._fn, self._isbool, self._mask = "_flag_text", False, M_VIDEO | EV_HBB
			if cond in CAM_FNS:
				self._cam_on()
			if cond == "_is_recording":
				self._rec_on()
			return
		spec = TYPES.get(name)
		if spec is None:
			print("[HdsInfo] tip necunoscut: %r" % (arg,))
			return
		self._fn, self._isbool, self._mask = spec
		if self._fn in CAM_FNS:
			self._cam_on()
		if self._fn == "_is_recording":
			self._rec_on()
		if self._fn in ("_sel_audio", "_sel_sub") and len(self._opts) > 1:
			C.sel_visible("a" if self._fn == "_sel_audio" else "s", self._opts[1])
		if self._fn == "_epg_row" and len(self._opts) > 1:
			C.epg_visible(self._opts[1])

	def _cam_on(self):
		self._cam = True
		C.cam_subscribe(self)

	def _rec_on(self):
		if hasattr(C, "rec_subscribe"):
			C.rec_subscribe(self)

	def _on_rec(self):
		"""Called by HdsCommon when a recording starts or stops (Navigation.record_event)."""
		try:
			self._val = None
			self._what = None
			Converter.changed(self, (self.CHANGED_ALL,))
		except Exception as e:
			if C is not None:
				C.log_once("rec", e)

	# ------------------------------------------------------------ link with enigma2

	_nespus = False    # the value was dropped with the page hidden and nothing below was told (see _on_page)

	def changed(self, what):
		try:
			kind = what[0]
			if kind == self.CHANGED_SPECIFIC:
				event = what[1]
				if event not in _EVBITS:
					return
				bits = _EVBITS[event]
				if bits & EV_START and C is not None:
					if what is not _PAZA._what and what[1] == _EV_START and _EV_START is not None:
						_PAZA.la_start(self.source, what)
				if bits & EV_EPG and C is not None:
					C.epg_changed(what)
				if self._cam and C is not None and what[1] in _CAMEV:
					C.cam_event(what, _CAMEV[what[1]])
				if self._page and C is not None and _pagina_ascunsa(self._page):
					# Its page is not visible: nothing to the widget; it is re-read upon entering the page.
					self._val = None
					self._what = None
					self._nespus = True
					return
				if self._label is not None and not self._filters and self._ifvalue is None:
					if C is not None and (C.lang_gen() != self._gen or bits & self._mask):
						self._val = None
						Converter.changed(self, what)
					return
				if bits & self._mask:
					self._val = None
					self._what = what
					if self._amana:
						if what[1] == _EV_END and _EV_END is not None and _amana_end(self, what):
							return
						_renunta_end(self)
					Converter.changed(self, what)
					self._rearm()
				return
			if kind == self.CHANGED_POLL:
				return
			self._val = None
			self._what = None
			if self._page and C is not None and _pagina_ascunsa(self._page):
				self._nespus = True
				return
			Converter.changed(self, what)
			self._rearm()
		except Exception as e:
			if C is not None:
				C.log_once("changed", e)

	def _trimite_amanat(self, what, cititor):
		"""The evEnd postponed by _amana_end, at the 0 ms clock: sent only if no other event has arrived since then,
		with the service values from evEnd (same text as if it had been sent then)."""
		if self._what is not what:
			return
		self._val = None
		self._cititor = cititor
		try:
			Converter.changed(self, what)
		finally:
			self._cititor = None
		self._rearm()

	def _on_page(self):
		"""Called by HdsCommon.page_set when this converter's page enters or leaves the screen."""
		try:
			vechi = self._val
			self._val = None
			# VIT2212A: a value that changed while the page was hidden was told to nobody; one label may have read it since (its waking), so
			# "the same value" does not mean that the others below know it (the cover over the signal bar stayed on, Pro, page 1)
			nespus, self._nespus = self._nespus, False
			# page_set does not transmit a common event like page_refresh.
			self._cititor = cititorPagina(self.source)
			self._what = None
			if vechi is not None and not nespus and self._get() == vechi:
				self._rearm()
				return
			Converter.changed(self, (self.CHANGED_ALL,))
			self._rearm()
		except Exception as e:
			if C is not None:
				C.log_once("page", e)
		finally:
			self._cititor = None

	def _on_refresh(self, what):
		"""Called by HdsCommon.page_refresh after a display selection: same `what` for the whole page,
		so the service is read only once."""
		try:
			self._val = None
			self._what = what
			Converter.changed(self, (self.CHANGED_ALL,))
		except Exception as e:
			if C is not None:
				C.log_once("refresh", e)

	def _on_cam(self):
		"""Called by HdsCommon when a CI slot state has changed (ciStateChanged)."""
		try:
			if self._page and C is not None and _pagina_ascunsa(self._page):
				return
			self._val = None
			self._what = None
			Converter.changed(self, (self.CHANGED_ALL,))
		except Exception as e:
			if C is not None:
				C.log_once("cam", e)

	# ------------------------------------------------------------ first appearance of a widget

	def connectDownstream(self, downstream):
		Converter.connectDownstream(self, downstream)
		try:
			self._primed.discard(id(downstream))
		except Exception:
			pass

	def checkSuspend(self):
		Converter.checkSuspend(self)
		try:
			if not self.suspended:
				self._prime()
		except Exception as e:
			if C is not None:
				C.log_once("prime", e)

	def _prime(self):
		"""A widget shown for the first time receives a CHANGED_ALL event.

		render="Picon" (on multiple images) does nothing on CHANGED_DEFAULT, the only message
		at creation. A screen created after zap (SecondInfoBar) would remain empty until the
		next zap. checkSuspend is called at every display of any linked widget, so it also works when
		the converter is shared between InfoBar and SecondInfoBar and remains awake.
		"""
		down = self.downstream_elements
		primed = self._primed
		for d in list(down):
			# VIT2112A: the hidden ones first and without any call: with the Pro theme each converter of the menu panel has
			# ~20 labels below it (the menus kept ready), and every waking asked all of them (2,600 calls at one menu)
			try:
				if d._Element__suspended:
					continue
			except AttributeError:
				if getattr(d, "suspended", True):
					continue
			k = id(d)
			if k in primed or not getattr(d, "instance", None):
				continue
			primed.add(k)
			d.changed((self.CHANGED_ALL,))
		if len(primed) > len(down):
			primed.intersection_update([id(d) for d in down])

	# ------------------------------------------------------------ time type timer

	def doSuspend(self, suspended):
		if self._fn == "_bitrate" and "FirstBar" in self._opts:
			# Element calls doSuspend before changing self.suspended.
			self._bitrate_visible = not suspended
			self._val = None
			self._what = None
			self._due = None
		if self._fn not in TIMED:
			return
		try:
			if suspended:
				if self._tick is not None:
					self._tick.poll_enabled = False
			else:
				self._on_tick()
		except Exception as e:
			if C is not None:
				C.log_once("doSuspend", e)

	def _on_tick(self):
		"""On display and at every tick: new text for the widget, then the next wake-up."""
		try:
			self._val = None
			self._what = None
			Converter.changed(self, (self.CHANGED_POLL,))
			self._arm()
		except Exception as e:
			if C is not None:
				C.log_once("tick", e)

	def _rearm(self):
		"""Event changed while visible: wake-up moves to the new minute (or restarts)."""
		if self._fn in TIMED and not self.suspended:
			self._arm()

	def _arm(self):
		if self._val is None:
			self._get()
		due = self._due
		t = self._tick
		if due is None:
			if t is not None:
				t.poll_enabled = False
			return
		ms = max(1000, min(61000, int((due - C._now()) * 1000) + 50))
		if t is None:
			t = self._tick = _Tick(self)
		t.poll_interval = ms
		if not t.poll_enabled:
			t.poll_enabled = True

	def _get(self):
		v = self._val
		if v is not None:
			return v
		v = EMPTY
		try:
			if C is None:
				v = EMPTY
			elif self._page and _pagina_ascunsa(self._page):
				self._due = None
				v = EMPTY
			elif self._label is not None:
				self._gen = C.lang_gen()
				r = (self._cititor or cititorPagina(self.source, self._what)) if (self._filters or self._ifvalue) else None
				if self._filters and not C.filter_ok(r, self._filters):
					v = EMPTY
				elif self._ifvalue is not None and not getattr(self, self._ifvalue)(r):
					v = EMPTY
				else:
					t = C.tr(self._label)
					if self._label in ETICHETE_IPTV and self._e_canal_iptv():
						t = _(ETICHETE_IPTV[self._label])
					if self._upper:
						t = C.upper(t)
					v = (C.out(C.ltr(t)), bool(t))
			elif self._fn is not None:
				r = self._cititor if self._cititor is not None else cititorPagina(self.source, self._what)
				if self._filters and not C.filter_ok(r, self._filters):
					self._due = None
					res = None
				else:
					res = getattr(self, self._fn)(r)
				if self._isbool:
					v = ("", bool(res))
				else:
					t = C.u(res)
					v = (C.out(C.ltr(t)), bool(t))
		except Exception as e:
			v = EMPTY
			if C is not None:
				C.log_once(self._fn or "label", e)
		self._val = v
		return v

	@cached
	def getText(self):
		try:
			return self._get()[0]
		except Exception:
			return ""

	@cached
	def getBoolean(self):
		try:
			return self._get()[1]
		except Exception:
			return False

	@cached
	def getValue(self):
		return 0

	text = property(getText)
	boolean = property(getBoolean)
	value = property(getValue)
	range = 100

	def destroy(self):
		if getattr(self, "_setare_rezolutie", None) is not None:
			self._setare_rezolutie.removeNotifier(self._numarSchimbat)
			self._setare_rezolutie = None
		if getattr(self, "_setare_codec", None) is not None:
			self._setare_codec.removeNotifier(self._numarSchimbat)
			self._setare_codec = None
		if getattr(self, "_setare_bitrate", None) is not None:
			self._setare_bitrate.removeNotifier(self._bitrateSchimbat)
			self._setare_bitrate = None
		if getattr(self, "_setare_rezolutie_bara", None) is not None:
			self._setare_rezolutie_bara.removeNotifier(self._numarSchimbat)
			self._setare_rezolutie_bara = None
		self._bitrate_visible = False
		if getattr(self, "_setare_numar", None) is not None:
			self._setare_numar.removeNotifier(self._numarSchimbat)
			self._setare_numar = None
		try:
			if C is not None:
				C.page_unsubscribe(self)
				C.cam_unsubscribe(self)
				if hasattr(C, "rec_unsubscribe"):
					C.rec_unsubscribe(self)
		except Exception:
			pass
		try:
			t = self._tick
			self._tick = None
			if t is not None:
				t.poll_enabled = False
				t._owner = None
				Poll.destroy(t)
		except Exception:
			pass
		try:
			self._val = None
			self._what = None
			Converter.destroy(self)
		except Exception:
			pass

	# ------------------------------------------------------------ helpers

	def _etp(self, r):
		"""(transponder, type) for reception fields; for DAB/T2-MI via stream, the carrier."""
		return C.reader_etp(r)

	def _radio(self, r):
		"""Radio: service type 2 or A (like enigma2 radio list), DAB, stream with audio-only address,
		or file / recording without video PID but with audio PID (recording of a radio station has 1:0:0)."""
		return bool(r._memo("radio", lambda: self._radio_calc(r)))

	def _radio_calc(self, r):
		ref = r.ref()
		if ref["stype"] in C.RADIO_STYPES or r.is_dab():
			return True
		k = r.kind()
		if k == "ip":
			return C.is_audio_url(ref["path"])
		if k in ("record", "file"):
			if C.is_audio_url(ref["path"]):
				return True
			return r.geti("sVideoPID") <= 0 and r.geti("sAudioPID") > 0 and r.geti("sVideoHeight") <= 0
		return False

	def _height(self, r):
		if self._radio(r):
			return -1
		return _PAZA.marime(r)[1]

	def _dab_name(self, r):
		d = r.rj()
		t = C.u(d.get("tip")).upper() if d else u""
		if t == u"DAB":
			return u"DAB"
		codec = r.gets("sTagCodec").upper()
		if codec.startswith(u"DAB ") and not codec.startswith(u"DAB+"):
			return u"DAB"
		return u"DAB+"

	def _t2_name(self, r):
		"""A DVB-T2 program from satellite (local relay, http://127.0.0.1:<port>/t2/...): "DVB-T2", as in the channel
		list; a program from a distribution stream on 30W (abertis type in receptie.json: Spanish terrestrial multiplex,
		DVB-T, carried entirely in one PID): "DVB-T"; other T2-MI stream (transponder, different URL): "T2-MI"."""
		ref = r.ref()
		if ref["url"] and C.is_local_host(ref["host"]) and [p.lower() for p in ref["urlpath"]][:1] == [u"t2"]:
			if self._t2_abertis(r):
				return u"DVB-T"
			return u"DVB-T2"
		return u"T2-MI"

	def _t2_abertis(self, r):
		return C.u(C.rj_dict(r.rj() or {}, "t2").get("fel")) == u"abertis"

	# ------------------------------------------------------------ text

	def _flux_iptv(self, r):
		return C.iptv_flux(r)

	def _is_iptv(self, r):
		return C.iptv_ref(r) is not None

	def _iptv_video(self, r):
		"""Resolution and codec: the playback service provides the codec in the stream tags, H.264 (High Profile)."""
		return [self._resolution(r), self._video_codec(r) or r.gets("sTagVideoCodec").split(u" (")[0]]

	def _iptv_tampon(self, r, f):
		t = C.tampon_flux(f)
		return _("tampon %s") % t if t else u""

	def _iptv_stare(self, r):
		self._due = None
		f = self._flux_iptv(r)
		if f is None:
			return u""
		self._due = C._now() + IPTV_PAS_S
		# The active overlay owns the startup indication. Keep diagnostics
		# available in the separate technical screen outside a zap.
		from sys import modules
		bara = getattr(getattr(modules.get("Screens.InfoBar"), "InfoBar", None), "instance", None)
		legaturi = getattr(bara, "hdsIptvRedare", None)
		if legaturi and getattr(getattr(legaturi[0], "ecran", None), "vizibil", False):
			return u""
		from Components.HdsIptvRedare import textRaspuns, textViteza
		if not f.get("direct") and not f.get("trimis"):
			return textViteza(f.get("viteza"))
		ping = _("Ping %s") % (textRaspuns(f.get("raspuns_ms")) or "-")
		debit = C.debit_flux(f) or _("Debit") + " -"
		tampon = self._iptv_tampon(r, f) or _("Tampon") + " -"
		if self._page == 1:
			return u"\n".join([ping, debit, tampon, C.join(self._iptv_video(r))])
		# In InfoBar Pro there are two rows of 312 px, in Classic one row of 526 px.
		# Resolution and codec are displayed side by side in BarLeft.
		if self._fit and self._fit[2] <= 526:
			return C.join([ping, debit]) + u"\n" + tampon if self._fit[2] <= 312 else C.join([ping, debit, tampon])
		return C.join([ping, debit, tampon] + self._iptv_video(r))

	def _tech_left(self, r):
		self._due = None
		f = self._flux_iptv(r)
		if f is not None:
			self._due = C._now() + IPTV_PAS_S
			return C.join([self._iptv_tampon(r, f)] + self._iptv_video(r) + [r.gets("sTagAudioCodec").split(u" (")[0]])
		k = r.kind()
		if not k:
			return u""
		if k in DVB_KINDS:
			# TechLeft,Short: without satellite name and without FEC (bottom bar area).
			linie = C.tp_line(r.tp(), k, "Short" in self._opts)
			if "Retea" in self._opts and k == "c":
				# TechLeft,...,Network: for cable, the network name read during scan instead of the word "Cable".
				retea = self._retea_nume(r)
				cablu = C.tr("rec_cable")
				if retea and linie.startswith(cablu):
					linie = retea + linie[len(cablu):]
			return linie
		if k == "record":
			tp = r.tp()
			return C.join([C.tr("rec_record"), C.carrier_short(tp)])
		if k == "file":
			return C.tr("rec_file")
		if r.is_dab():
			dab = C.rj_dict(r.rj() or {}, "dab")
			ens = C.u(dab.get("ansamblu")) or r.gets("sDABEnsembleLabel")
			carrier = C.carrier_short(r.carrier_tp())
			if not ens and not carrier and k == "dab_relay":
				return C.join([self._dab_name(r), C.tr("local_stream")])
			return C.join([self._dab_name(r), ens, carrier])
		if r.is_t2mi():
			tp = r.carrier_tp()
			t2 = C.rj_dict(r.rj() or {}, "t2")
			plp = C.ival(t2, "plp_id")
			if self._t2_abertis(r):
				pid = C.ival(t2, "t2mi_pid")
				return C.join([C.system_text(tp, C.tp_kind(tp)), C.carrier_short(tp), (u"PID %d" % pid) if pid > 0 else u""])
			return C.join([self._t2_name(r), C.carrier_short(tp), (u"PLP %d" % plp) if plp >= 0 else u""])
		host = r.ref()["host"]
		return C.join([C.tr("rec_ip"), C.tr("local_stream") if C.is_local_host(host) else host])

	def _bar_left(self, r):
		# The existing technical row remains the factory choice. The short row uses
		# the current reception, including a relayed carrier, rather than a spare tuner.
		if self._is_iptv(r):
			self._due = C._now() + IPTV_PAS_S
			return C.join(self._iptv_video(r) + [r.gets("sTagAudioCodec").split(u" (")[0]])
		if not C.optiune_usage("hds_bara_stanga_personalizata", False):
			text = self._tech_left(r)
		else:
			mode = C.optiune_usage("hds_bara_stanga", "full")
			if mode == "access":
				text = self._access_text(r, True)
			elif mode == "type":
				if r.kind() == "ip":
					text = u"IPTV"
				else:
					tp, kind = self._etp(r)
					n, unused = self._tuner_n(r, DVB_KINDS)
					text = C.join([chr(65 + n) if 0 <= n <= 25 else u"", C.system_text(tp, kind)])
			else:
				text = C.join([self._tuner_full(r), self._tech_left(r)])
		# Apply a choice made in the web page while the bar is still visible.
		self._due = C._now() + 2
		return text

	def _tech_right(self, r):
		self._due = None   # MI9: on radio, _bitrate starts the clock while the bitrate is being measured.
		if r.info() is None:
			return u""
		# NoAccess: no access; the bar writes it separately (HdsSignal AccessRest / AccessBox), with the system currently used in the box.
		access = u"" if "NoAccess" in self._opts else self._access_text(r, True)
		if self._radio(r):
			n, codec, lang = r.audio()
			return C.join([codec, self._bitrate(r), access])
		codec = self._video_codec(r)
		# Only the proprietary bar declares a separate label; other screens keep the codec.
		if "CodecBar" in self._opts and codec and self._video_codec_bar(r) == codec:
			codec = u""
		return C.join([self._resolution(r), codec, access])

	def _satellite(self, r):
		if self._is_iptv(r):
			return _("Internet")
		k = r.kind()
		tp, kk = self._etp(r)
		if kk == "s":
			pos = C.ival(tp, "orbital_position")
			if pos >= 0:
				return C.sat_full(pos)
		if kk == "c":
			# For cable, the operator network name read during scan (Components/HdsRetele.py), when known.
			return self._retea_nume(r) or C.tr("rec_cable")
		if kk == "t":
			return C.tr("rec_terr")
		if kk == "a":
			return C.tr("rec_atsc")
		if k == "record":
			return C.tr("rec_record")
		if k == "file":
			return C.tr("rec_file")
		if k in ("ip", "dab_relay", "dab_streamer", "t2mi_url"):
			return C.tr("rec_ip")
		return u""

	def _retea_info(self, r):
		"""Network of the played service from previous scans ({"retea", "nid", "lcn", ...}), or None; once per read."""
		if r.info() is None or r.kind() not in DVB_KINDS:
			return None

		def citeste():
			R = _retele()
			return R.pentru_ref(r.sref()) if R is not None else None
		return r._memo("retea_scanata", citeste)

	def _retea_nume(self, r):
		info = self._retea_info(r)
		return C.u(info.get("retea")) if info else u""

	def _network(self, r):
		info = self._retea_info(r)
		if not info:
			return u""
		nume = C.u(info.get("retea"))
		return C.join([nume, u"NID %d" % int(info.get("nid") or 0)]) if nume else u"NID %d" % int(info.get("nid") or 0)

	def _lcn(self, r):
		info = self._retea_info(r)
		return (u"%d" % int(info["lcn"])) if info and info.get("lcn") else u""

	def _orbital(self, r):
		tp, kk = self._etp(r)
		pos = C.ival(tp, "orbital_position")
		return C.orbital(pos) if kk == "s" and pos >= 0 else u""

	def _frequency(self, r):
		tp, kk = self._etp(r)
		return C.freq_long(tp, kk) if kk else u""

	def _polarization(self, r):
		tp, kk = self._etp(r)
		if kk != "s":
			return u""
		key = C.SAT_POL_KEY.get(C.ival(tp, "polarization"))
		return C.tr(key) if key else u""

	def _symbol_rate(self, r):
		tp, kk = self._etp(r)
		return C.symbol_rate(tp) if kk in ("s", "c") else u""

	def _fec(self, r):
		tp, kk = self._etp(r)
		return C.fec_text(tp, kk) if kk in ("s", "c", "t") else u""

	def _modulation(self, r):
		tp, kk = self._etp(r)
		return C.modulation_text(tp, kk)

	def _sr_fec(self, r):
		tp, kk = self._etp(r)
		if kk in ("s", "c"):
			return C.join([C.symbol_rate(tp), C.fec_text(tp, kk)])
		if kk == "t":
			return C.join([C.bandwidth_text(tp), C.fec_text(tp, kk)])
		return u""

	def _system(self, r):
		tp, kk = self._etp(r)
		return C.system_text(tp, kk)

	def _mis_pls(self, r):
		tp, kk = self._etp(r)
		if kk != "s":
			return u""
		return C.mis_pls(tp) or C.tr("no_value")

	def _rolloff(self, r):
		tp, kk = self._etp(r)
		if kk != "s" or C.ival(tp, "system") != 1:
			return u""
		v = C.ROLLOFF.get(C.ival(tp, "rolloff"))
		return C.fmt_dec(v, 2) if v else u""

	def _reception_type(self, r):
		k = r.kind()
		if not k:
			return u""
		if r.is_dab():
			return self._dab_name(r)
		if r.is_t2mi():
			return self._t2_name(r)
		if k == "s":
			return C.sat_system(r.tp())
		if k == "c":
			return u"DVB-C"
		if k == "t":
			return u"DVB-T2" if C.ter_is_t2(r.tp()) else u"DVB-T"
		if k == "a":
			return u"ATSC"
		if k in ("file", "record"):
			return u"FILE"
		return u"IP"

	def _reception_name(self, r):
		k = r.kind()
		if not k:
			return u""
		if r.is_dab():
			return self._dab_name(r)
		if r.is_t2mi():
			return self._t2_name(r)
		names = {"s": "rec_sat", "c": "rec_cable", "t": "rec_terr", "a": "rec_atsc", "file": "rec_file", "record": "rec_record"}
		return C.tr(names.get(k, "rec_ip"))

	def _video_codec(self, r):
		if self._radio(r):
			return u""
		return C.VIDEO_CODEC.get(r.geti("sVideoType"), u"")

	def _video_codec_bar(self, r):
		ref = getattr(getattr(self, "source", None), "serviceref", None)
		try:
			# The marker belongs only to the explicitly selected software service.
			if ref is not None and ref.getData(7) in (0x48445357, 0x48445359):
				return _("Imagine prin procesor (576p)")
			if ref is not None and ref.getData(7) in (0x48445356, 0x48445358):
				return _("Software video (720p)")
		except (AttributeError, TypeError):
			pass
		if not C.optiune_usage("hds_codec_bara", False):
			return u""
		return self._video_codec(r)

	def _resolution_bar(self, r):
		return self._resolution(r) if C.optiune_usage("hds_rezolutie_bara", False) else u""

	def _scan(self, r, h, fps):
		"""Letter p / i / "" after height.

		Some boards report progressive=0 even at 720p50 (Viper 4K V20, HiSilicon), so: 720 and
		2160 are always p (720i does not exist in DVB); otherwise what the board says; if
		the board does not say, only for DVB reception: 1080 based on frames, 576 i.
		"""
		if h >= 2000 or 700 <= h <= 740:
			return u"p"
		prog = r.geti("sProgressive")
		if prog in (0, 1):
			return C.PROGRESSIVE[prog]
		k = r.kind()
		if k not in DVB_KINDS and k not in ("record", "t2mi_url"):
			return u""
		if 1000 <= h <= 1100:
			if fps >= 48000:
				return u"p"
			return u"i" if fps > 0 else u""
		if 570 <= h <= 580:
			return u"i"
		return u""

	def _resolution(self, r):
		if self._radio(r):
			return u""
		w, h = _PAZA.marime(r)
		if w <= 0 or h <= 0:
			return u""
		fps = cadre_miimi(r.geti("sFrameRate"))
		scan = self._scan(r, h, fps)
		# OPT1412A (forum 531 #8859, DM920): with "Full resolution in channel bar" (config.usage.hds_rezolutie_intreaga, No by
		# default) and short form, it writes the width: 1920x1080i 50; with No, it remains 1080i 50, as before.
		if "Short" in self._opts and not C.optiune_usage("hds_rezolutie_intreaga", False):
			text = u"%d%s" % (h, scan)  # Resolution,Short / Video,Short / TechRight,Short: 720p 50, 1080i 50
		else:
			text = u"%dx%d%s" % (w, h, scan)
		if scan == u"i" and 0 < fps < 48000:
			fps *= 2  # Board provides frames; for interlaced, fields are written: 1080i 50, 576i 50.
		if fps > 0:
			text += u" %d" % ((fps + 500) // 1000)
		return text

	def _video(self, r):
		return C.join([self._video_codec(r), self._resolution(r)])

	def _format(self, r):
		if self._radio(r) or _PAZA.marime(r)[0] <= 0:
			return u""
		a = r.geti("sAspect")
		aspect = u"16:9" if a in C.ASPECT_WIDE else (u"4:3" if a in C.ASPECT_43 else u"")
		return C.join([aspect, C.GAMMA.get(r.geti("sGamma"), u"")])

	def _audio(self, r):
		n, codec, lang = r.audio()
		return C.join([codec, lang])

	def _audio_codec(self, r):
		return r.audio()[1]

	def _audio_language(self, r):
		return r.audio()[2]

	def _tracks(self, r):
		""""Audio track count: 3 · Subtitle count: 1" ("label: number" format does not require plural in any language)."""
		n = r.audio()[0]
		s = r.subtitles()
		if n <= 0 and s <= 0:
			return u""
		return C.join([u"%s: %d" % (C.tr("cnt_audio"), max(n, 0)), u"%s: %d" % (C.tr("cnt_subs"), max(s, 0))])

	def _bitrate(self, r):
		self._due = None
		if self._page == 1:
			f = self._flux_iptv(r)
			if f is not None:
				self._due = C._now() + IPTV_PAS_S
				return C.debit_flux(f)
		if "Mbps" in self._opts:
			return self._bitrate_mbps(r)
		dab = C.rj_dict(r.rj() or {}, "dab")
		kb = C.ival(dab, "kbit")
		if kb > 0:
			return u"%d kbit/s" % kb
		# DVB: measured bitrate (video + audio), see BITRATE_PAS_S; until the first measurement, what the stream reports.
		if C.isi("sVideoBitrate") is not None and r.kind() in DVB_KINDS:
			self._due = C._now() + BITRATE_PAS_S
			v, a = r.geti("sVideoBitrate"), r.geti("sAudioBitrate")
			if v > 0 or a > 0:
				return u"%d kbit/s" % (max(v, 0) + max(a, 0))
		v = r.geti("sTagBitrate")
		if v > 0:
			return u"%d kbit/s" % (v // 1000 if v >= 1000 else v)
		if v == -2:
			s = r.gets("sTagBitrate")
			return s[:16]
		return u""

	def _bitrate_mbps(self, r):
		"""Use live video/audio counters in kbit/s or the player's tag in bit/s."""
		if "FirstBar" in self._opts and (not self._bitrate_visible or
			self._setare_bitrate is None or not self._setare_bitrate.value):
			return u""
		if self._what and self._what[0] == self.CHANGED_SPECIFIC and self._what[1] == _EV_END:
			return u""
		if r.info() is None:
			return u""
		kind = r.kind()
		# The native DVB service can count packets before the frontend
		# reports its type, and for HTTP transport streams without a tuner.
		native = kind in DVB_KINDS or (kind in ("", "ip") and r.sref().startswith(("1:", "257:")))
		if native and C.isi("sVideoBitrate") is not None:
			self._due = C._now() + BITRATE_PAS_S
			v, a = r.geti("sVideoBitrate"), r.geti("sAudioBitrate")
			if (v > 0 or a > 0) and "FirstBar" in self._opts and C.optiune_usage("hds_bara_bitrate_separat", False):
				# Keep both values within the 216 px Classic and 228 px Pro labels.
				return C.join([self._mbps(v * 1000).replace(u" Mbps", u"M") if v > 0 else u"", (u"%dk" % a) if a > 0 else u""])
			if v > 0 or a > 0:
				return self._mbps((max(v, 0) + max(a, 0)) * 1000)
			if kind != "ip":
				# Wait for the first DVB sample instead of showing a stale tag.
				return u""
		elif kind == "ip":
			# Tag-only changes do not emit evUpdatedInfo.
			self._due = C._now() + BITRATE_PAS_S
		bps = r.geti("sTagBitrate")
		return self._mbps(bps) if bps > 0 else u""

	@staticmethod
	def _mbps(bps):
		# One decimal place, rounding half up; below 0.05 we keep three decimal
		# places, so a positive measurement does not become a fictitious zero.
		if bps >= 50000:
			n = (bps + 50000) // 100000
			return u"%d.%d Mbps" % (n // 10, n % 10)
		n = (bps + 500) // 1000
		return (u"0.%03d Mbps" % n) if n else u"<0.001 Mbps"

	def _ids(self, r):
		if r.info() is None:
			return u""
		vals = [r.geti("sSID"), r.geti("sTSID"), r.geti("sONID")]
		if max(vals) <= 0:
			return u""
		if "Hex" in self._opts:
			return C.join([(u"%04X" % v) if v >= 0 else u"-" for v in vals])
		return C.join([(u"%d" % v) if v >= 0 else u"-" for v in vals])

	def _pids(self, r):
		v = r.geti("sVideoPID")
		a = r.geti("sAudioPID")
		if v <= 0 and a <= 0:
			return u""
		f = lambda x: (u"%d" % x) if x > 0 else u"-"
		return u"%s / %s" % (f(v), f(a))

	def _pcr_pmt(self, r):
		pcr = r.geti("sPCRPID")
		pmt = r.geti("sPMTPID")
		return C.join([(u"PCR %d" % pcr) if pcr > 0 else u"", (u"PMT %d" % pmt) if pmt > 0 else u""])

	def _access_text(self, r, short):
		k = r.kind()
		if k not in DVB_KINDS and k != "record":
			return u""
		if short:
			# Access page header: the system currently decrypted first, "+N" for the others.
			if getattr(self, "_page", 0) == 4 and hasattr(C, "access_head"):
				return C.access_head(r)
			return C.access_short(r)
		caids = r.caids()
		if caids:
			groups = C.group_caids(caids)
			parts = []
			for name, cs in groups[:3]:
				if name.startswith(u"0x"):
					parts.append(name)
				else:
					parts.append(u"%s (%s)" % (name, u", ".join([u"%04X" % c for c in cs[:3]])))
			return C.join(parts)
		# Three states; nothing while unknown (previously: FTA until PMT arrived).
		acces = r.acces()
		if acces == "criptat":
			return C.tr("encrypted")
		if acces == "fta":
			return C.tr("fta_short") if short else C.tr("fta")
		return u""

	def _access(self, r):
		return self._access_text(r, "Short" in self._opts)

	def _caids(self, r):
		return u" ".join([u"%04X" % c for c in r.caids()])

	def _txt_hbbtv(self, r):
		if r.info() is None:
			return u""
		t = r.geti("sTXTPID")
		# HbbTV: on the HDSatelit image from the track database (HdsCommon.hbbtv_semnalat), "unknown" when the database does not know.
		return C.join([(u"PID %d" % t) if t > 0 else C.tr("no_value"), C.text_hbbtv(r)])

	def _provider(self, r):
		return r.gets("sProvider")

	def _reference(self, r):
		"""Reference of the played service, for render="Picon" (like ServiceName Reference, without .meta). A started stream (servicemp3) does not provide
		it via info: navigation knows it, so its logo can be found on the bar and radio screen."""
		return self._ref_dvbi(r) if r.info() is not None else u""

	def _numar_lista(self, r):
		"""Number of the channel played in the channel list (0 = no number), read once per event for all
		widgets linked to the same source (the number, the two names)."""
		return r._memo("numar_lista", lambda: numar_canal(self.source, r.sref())) or 0

	def _channel_number(self, r):
		"""Number from the channel list (like render="ChannelNumber"); empty or `---` (Dashes option)."""
		if "Infobar" in self._opts and not C.optiune_usage("hds_bara_numar", True):
			return u""
		if r.info() is None:
			return u""
		n = self._numar_lista(r)
		if n > 0:
			return u"%d" % n
		return u"---" if "Dashes" in self._opts else u""

	def _name(self, r):
		"""Name of the played service (like ServiceName). IfNumber: only when the channel has a number in the list; IfNoNumber: only when
		it does not. Two widgets with these options move the name into the number's place when the number is missing."""
		i = r.info()
		if i is None:
			return u""
		opts = self._opts
		if "IfNumber" in opts or "IfNoNumber" in opts:
			if (self._numar_lista(r) > 0) != ("IfNumber" in opts):
				return u""
		nume = r._memo("nume_serviciu", lambda: _nume_serviciu(i)) or u""
		if nume and SEMN_IPTV in (r.sref() or u""):
			# Internet channel started without a name (from web page, at receiver startup): otherwise its key would be visible.
			try:
				from Components import HdsIptvAdrese
				return C.u(HdsIptvAdrese.numeCanal(r.sref(), nume))
			except ImportError:
				pass
		return nume

	# ------------------------------------------------------------ extended technical page: transponder

	def _row_index(self, limita=None):
		"""Row number from the argument (`AudioTrack,2` -> 1), or -1 if missing / outside 1..6 (old types,
		as before) or 1..32 (page 3 rows with cursor, `limit=C.ROW_LIMIT`)."""
		try:
			n = int(self._opts[0])
		except Exception:
			return -1
		return n - 1 if 1 <= n <= (limita or C.MAX_ROWS) else -1

	def _ter_tp(self, r):
		tp, kk = self._etp(r)
		return tp if kk == "t" else None

	def _bandwidth(self, r):
		tp = self._ter_tp(r)
		return C.bandwidth_text(tp) if tp is not None else u""

	def _constellation(self, r):
		tp = self._ter_tp(r)
		return C.enum_auto(tp, "constellation", C.TER_CONST, 3) if tp is not None else u""

	def _code_rate(self, r):
		tp = self._ter_tp(r)
		return C.code_rate_text(tp) if tp is not None else u""

	def _guard_interval(self, r):
		tp = self._ter_tp(r)
		return C.enum_auto(tp, "guard_interval", C.TER_GUARD, 4) if tp is not None else u""

	def _transmission_mode(self, r):
		tp = self._ter_tp(r)
		return C.enum_auto(tp, "transmission_mode", C.TER_TMODE, 2) if tp is not None else u""

	def _hierarchy(self, r):
		"""DVB-T only (does not exist in DVB-T2)."""
		tp = self._ter_tp(r)
		if tp is None or C.ter_is_t2(tp):
			return u""
		v = C.ival(tp, "hierarchy_information")
		if v == 0:
			return C.tr("none")
		return C.enum_auto(tp, "hierarchy_information", C.TER_HIER, 4)

	def _plp(self, r):
		tp = self._ter_tp(r)
		if tp is None or not C.ter_is_t2(tp):
			return u""
		plp = C.ival(tp, "plp_id")
		return (u"PLP %d" % plp) if plp >= 0 else u""

	def _inversion(self, r):
		tp, kk = self._etp(r)
		return C.on_off(tp, "inversion") if kk in ("s", "c", "t") else u""

	def _rolloff_pilot(self, r):
		tp, kk = self._etp(r)
		if kk != "s" or C.ival(tp, "system") != 1:
			return u""
		v = C.ROLLOFF.get(C.ival(tp, "rolloff"))
		return C.join([C.fmt_dec(v, 2) if v else u"", C.on_off(tp, "pilot")])

	def _t2mi(self, r):
		tp, kk = self._etp(r)
		if kk != "s":
			return u""
		plp = C.ival(tp, "t2mi_plp_id")
		if plp < 0:
			return C.tr("no_value")
		pid = C.ival(tp, "t2mi_pid")
		return C.join([u"PLP %d" % plp, (u"PID %d" % pid) if pid > 0 else u""])

	def _terr_channel(self, r):
		tp = self._ter_tp(r)
		return C.terr_channel_text(tp) if tp is not None else u""

	def _is_dvbt2(self, r):
		tp = self._ter_tp(r)
		return tp is not None and C.ter_is_t2(tp)

	def _is_dvbs2(self, r):
		tp, kk = self._etp(r)
		return kk == "s" and C.ival(tp, "system") == 1

	def _is_cable_annex_c(self, r):
		tp, kk = self._etp(r)
		return kk == "c" and C.ival(tp, "system") == 1

	# ------------------------------------------------------------ extended technical page: service

	def _dvb_service(self, r):
		return r.info() is not None and r.kind() in DVB_KINDS

	def _sid(self, r):
		if not self._dvb_service(r):
			return u""
		sid = r.geti("sSID")
		return (u"%d (%04X)" % (sid, sid)) if sid > 0 else u""

	def _tsid_onid(self, r):
		if not self._dvb_service(r):
			return u""
		return C.id_dec_hex([r.geti("sTSID"), r.geti("sONID")], 4)

	def _namespace(self, r):
		if not self._dvb_service(r):
			return u""
		return C.namespace_text(r.ref()["fields"], r.geti("sNamespace"))

	def _service_type(self, r):
		"""Type declared in the channel list (SDT); when the measured image contradicts it (HD channel declared SD, H.264 declared
		MPEG-2), it is clearly written that it is the declared one."""
		if not self._dvb_service(r):
			return u""
		stype = r.ref()["stype"]
		text = C.service_type_text(stype)
		if not text or self._radio(r):
			return text
		h = r.geti("sVideoHeight")
		codec = r.geti("sVideoType")
		sd_declared = stype in (0x01, 0x16)
		mpeg2_declared = stype in (0x01, 0x11)
		if (sd_declared and h >= 720) or (mpeg2_declared and codec in (1, 7)):
			return u"%s (%s)" % (text, C.tr("declared"))
		return text

	def _pid_one(self, r, name):
		if r.info() is None or r.kind() not in DVB_KINDS + ("record",):
			return u""
		v = r.geti(name)
		return (u"%d" % v) if 0 < v < 0x1FFF else u""

	def _pid_pmt(self, r):
		return self._pid_one(r, "sPMTPID")

	def _pid_pcr(self, r):
		return self._pid_one(r, "sPCRPID")

	def _pid_video(self, r):
		return self._pid_one(r, "sVideoPID")

	def _pid_txt(self, r):
		if r.info() is None or r.kind() not in DVB_KINDS + ("record",):
			return u""
		return self._pid_one(r, "sTXTPID") or C.tr("no_value")

	def _pid_audio_all(self, r):
		if r.kind() not in DVB_KINDS + ("record",):
			return u""
		rows, cur = r.track_list()
		pids = []
		for codec, lang, pid in rows:
			if pid > 0 and pid not in pids:
				pids.append(pid)
		if not pids:
			a = r.geti("sAudioPID")
			if a > 0:
				pids.append(a)
		return u" ".join([u"%d" % p for p in pids[:8]])

	def _pid_sub_all(self, r):
		if r.kind() not in DVB_KINDS + ("record",) or r.info() is None:
			return u""
		rows, cur = r.sub_list()
		pids = []
		for e in rows:
			if C.ival({"k": e[0]}, "k") == 0:
				p = C.ival({"p": e[1]}, "p")
				if 0 < p < 0x1FFF and p not in pids:
					pids.append(p)
		if not pids:
			return C.tr("no_value")
		return u" ".join([u"%d" % p for p in pids[:8]])

	def _ca_list(self, r):
		if r.kind() not in DVB_KINDS + ("record",):
			return []
		return C.ca_rows(r.caidpids(), r.caids())

	def _ca_row(self, r):
		i = self._row_index()
		rows = self._ca_list(r)
		return rows[i] if 0 <= i < len(rows) else u""

	def _ca_more(self, r):
		return C.more_text(len(self._ca_list(r)))

	# ------------------------------------------------------------ extended technical page: tracks

	def _audio_track(self, r):
		i = self._row_index()
		rows, cur = r.track_list()
		if not 0 <= i < len(rows):
			return u""
		codec, lang, pid = rows[i]
		return C.join([codec, lang, (u"PID %d" % pid) if pid > 0 else u""])

	def _audio_track_on(self, r):
		i = self._row_index()
		rows, cur = r.track_list()
		return 0 <= i < len(rows) and i == cur

	def _audio_more(self, r):
		return C.more_text(len(r.track_list()[0]))

	def _sub_track(self, r):
		i = self._row_index()
		rows, cur = r.sub_list()
		return C.sub_text(rows[i]) if 0 <= i < len(rows) else u""

	def _sub_track_on(self, r):
		i = self._row_index()
		rows, cur = r.sub_list()
		return 0 <= i < len(rows) and C.same_sub(rows[i], cur)

	def _sub_more(self, r):
		return C.more_text(len(r.sub_list()[0]))

	# ------------------------------------------------------------ page 3 with cursor (interactive display)

	def _sel_audio(self, r):
		i = self._row_index(C.ROW_LIMIT)
		rows, cur = r.track_list()
		if not rows:
			return C.tr("sel_no_audio") if i == 0 and r.info() is not None else u""
		k = C.sel_top(r, "a") + i if i >= 0 else -1
		if not 0 <= k < len(rows):
			return u""
		codec, lang, pid = rows[k]
		# Track chosen manually and remembered on the channel (HdsPisteLimbi): written next to it, so the user knows why it does not change.
		memo = C.tr("sel_memo") if C.piste_memorat(r)["a"] == k else u""
		return C.join([codec, lang, (u"PID %d" % pid) if pid > 0 else u"", memo])

	def _sel_audio_on(self, r):
		i = self._row_index(C.ROW_LIMIT)
		rows, cur = r.track_list()
		return i >= 0 and cur >= 0 and C.sel_top(r, "a") + i == cur

	def _sel_sub(self, r):
		i = self._row_index(C.ROW_LIMIT)
		if i < 0 or r.info() is None:
			return u""
		k = C.sel_top(r, "s") + i
		rows = r.sub_list()[0]
		m = C.piste_memorat(r)
		if k == 0:
			return C.join([C.tr("sel_no_subs"), C.tr("sel_memo") if m["s"] and m["s_t"] is None else u""])
		if not 0 < k <= len(rows):
			return u""
		memo = C.tr("sel_memo") if m["s"] and m["s_t"] is not None and C.same_sub(rows[k - 1], m["s_t"]) else u""
		return C.join([C.sub_text(rows[k - 1]), memo])

	def _sel_sub_on(self, r):
		i = self._row_index(C.ROW_LIMIT)
		if i < 0 or r.info() is None:
			return False
		k = C.sel_top(r, "s") + i
		rows, cur = r.sub_list()
		if k == 0:
			return cur is None
		return 0 < k <= len(rows) and C.same_sub(rows[k - 1], cur)

	def _sel_row(self, r):
		try:
			col, n = self._opts[0][:1], int(self._opts[0][1:])
		except Exception:
			return False
		return col in ("a", "s", "x") and n >= 1 and r.info() is not None and C.sel_on_row(r, col, n)

	def _sel_extra(self, r):
		i = self._row_index(C.ROW_LIMIT)
		ex = C.sel_extras(r)
		return C.extra_text(r, ex[i]) if 0 <= i < len(ex) else u""

	def _sel_more(self, r):
		col = self._opts[0] if self._opts else ""
		return C.sel_more(r, col) if col in ("a", "s") else u""

	def _sound_state(self, r):
		s = C.sunet_stare(r)
		return _nerupt((s.get("text") or u"") if s else u"")

	def _sound_why(self, r):
		s = C.sunet_stare(r)
		if not s:
			return u""
		return _nerupt(C.join([s.get("motiv") or u"", s.get("volum") or u""], u" "))

	def _hbbtv_row(self, r):
		if r.info() is None:
			return u""
		return u"%s: %s" % (C.tr("sel_hbbtv"), C.text_hbbtv(r))

	def _is_recording(self, r):
		return C.inregistrari_in_curs() > 0

	def _flag_text(self, r):
		cond, key = self._flag
		if not getattr(self, cond)(r):
			return u""
		if key == "flag_radio" and r.is_dab():
			# A DAB / DAB+ station: type label instead of RADIO, next to the name (as in the channel list).
			return self._dab_name(r)
		return C.tr(key)

	# ------------------------------------------------------------ pagini

	def _page_on(self, r):
		try:
			n = int(self._opts[0])
		except Exception:
			return False
		return n in C.PAGES and C.page_active() == n

	def _page_dot(self, r):
		"""Point k (1..6) exists: there are at least k valid pages (and more than one)."""
		i = self._row_index()
		pos, count = C.page_position()
		return count > 1 and 0 <= i < count

	def _page_dot_on(self, r):
		i = self._row_index()
		pos, count = C.page_position()
		return count > 1 and i == pos - 1

	def _page_dots(self, r):
		return C.page_dots() if len(C.page_valid()) > 1 else u""

	def _page_title(self, r):
		"""« 2 / 6 » · Antenna and tuner (`PageTitle,Upper` in uppercase)."""
		pos, count = C.page_position()
		t = C.tr(C.PAGE_KEYS.get(C.page_active(), "page_reception"))
		if C.page_active() == 1 and self._is_iptv(r):
			t = C.tr("rec_ip")
		if "Upper" in self._opts:
			t = C.upper(t)
		if count > 1:
			return u"«   %d / %d   »   ·   %s" % (pos, count, t)
		return t


	# ------------------------------------------------------------ page 2: antenna and tuner

	def _tuner_n(self, r, kinds):
		k = r.kind()
		if k not in kinds:
			# DAB+ station / DVB-T2 program via relay: tuner holding the carrier (from receptie.json).
			if k in C.FEL_FLUX_PURTATOR:
				ek = C.reader_etp(r)[1]
				if ek in kinds:
					return C.fe_number(r), ek
			return -1, k
		return C.fe_number(r), k

	def _sat_tuner(self, r):
		n, k = self._tuner_n(r, ("s",))
		if n < 0:
			return -1, -1
		return n, C.ival(C.reader_etp(r)[0], "orbital_position")

	def _tuner_full(self, r):
		n, k = self._tuner_n(r, DVB_KINDS)
		return C.tuner_full(n, k) if n >= 0 else u""

	def _nim_config_mode(self, r):
		n, k = self._tuner_n(r, ("s", "c", "t"))
		return C.config_mode_text(n, k) if n >= 0 else u""

	def _diseqc(self, r):
		n, pos = self._sat_tuner(r)
		return C.diseqc_text(n, pos) if n >= 0 else u""

	def _lnb(self, r):
		n, pos = self._sat_tuner(r)
		return C.lnb_text(n, pos) if n >= 0 else u""

	def _lnb_band(self, r):
		n, pos = self._sat_tuner(r)
		return C.lnb_band_text(n, r.tp()) if n >= 0 else u""

	def _rotor_mode(self, r):
		n, pos = self._sat_tuner(r)
		return C.rotor_mode_text(n, pos) if n >= 0 else u""

	def _has_rotor(self, r):
		n, pos = self._sat_tuner(r)
		return n >= 0 and C.has_rotor(n, pos)

	def _antenna_5v(self, r):
		n, k = self._tuner_n(r, ("t",))
		return C.antenna_5v_text(n) if n >= 0 else u""

	# ------------------------------------------------------------ page 5: program

	def _tr(self, fel, text):
		"""automatic guide translation (HdsCommon.epg_tr), where available"""
		fn = getattr(C, "epg_tr", None)
		return fn(fel, text) if fn is not None and text else text

	def _event_title(self, r):
		ev = C.event_data(r, 0)
		return self._tr("titlu", ev["name"]) if ev else u""

	def _event_times_text(self, r):
		return C.event_times_text(C.event_data(r, 0))

	def _event_short(self, r):
		ev = C.event_data(r, 0)
		if not ev or ev["short"] == ev["name"]:
			return u""
		return self._tr("scurta", ev["short"])

	def _event_long(self, r):
		ev = C.event_data(r, 0)
		if not ev or ev["ext"] == ev["short"]:
			return u""
		return self._tr("lunga", ev["ext"])

	def _genre(self, r):
		ev = C.event_data(r, 0)
		return C.genre_text(ev["genre"]) if ev else u""

	def _rating(self, r):
		ev = C.event_data(r, 0)
		return C.rating_text(ev["rating"]) if ev else u""

	def _next_event(self, r):
		"""`NextEvent,<i>`: 21:45  Tagesschau (i = 1..6)."""
		i = self._row_index()
		if i < 0 or r.info() is None:
			return u""
		rows = C.next_events(r)
		if i >= len(rows):
			return u""
		begin, title = rows[i]
		return u"%s  %s" % (C.hhmm(begin), self._tr("titlu", title))

	def _has_epg(self, r):
		return bool(C.event_data(r, 0))

	# ------------------------------------------------------------ page 5: channel guide, navigable

	def _epg_n(self):
		i = self._row_index(C.ROW_LIMIT)
		return i + 1 if i >= 0 else 0

	def _epg_row(self, r):
		n = self._epg_n()
		return C.epg_row_text(r, n) if n else u""

	def _epg_row_on(self, r):
		n = self._epg_n()
		return bool(n) and C.epg_on_row(r, n)

	def _epg_row_now(self, r):
		n = self._epg_n()
		return bool(n) and C.epg_row_now(r, n)

	def _epg_row_rec(self, r):
		n = self._epg_n()
		return bool(n) and C.epg_row_timer(r, n) == u"inregistrare"

	def _epg_row_zap(self, r):
		n = self._epg_n()
		return bool(n) and C.epg_row_timer(r, n) == u"comutare"

	def _epg_more(self, r):
		return C.epg_more_text(r)

	def _epg_has_list(self, r):
		return bool(C.epg_list(r))

	def _epg_sel_when(self, r):
		t = C.epg_when_text(r)
		return C.upper(t) if "Upper" in self._opts else t

	def _epg_sel_title(self, r):
		ev = C.epg_event(r)
		return self._tr("titlu", ev["name"]) if ev else u""

	def _epg_sel_times(self, r):
		return C.event_line(C.epg_event(r))

	def _epg_sel_texts(self, r):
		"""(short row, large area) from HdsCommon.epg_descrieri: a single decision for both (0.7.5, EPI: short text that
		does not fit on its row moves to the large area when the long description is missing)."""
		ev = C.epg_event(r)
		if hasattr(C, "epg_descrieri"):
			return C.epg_descrieri(ev)
		if not ev:
			return u"", u""
		scurt = u"" if ev["short"] == ev["name"] else (C.epg_short_line(ev) if hasattr(C, "epg_short_line") else ev["short"])
		return scurt, (u"" if ev["ext"] in (ev["short"], ev["name"]) else ev["ext"])

	def _epg_sel_short(self, r):
		return self._tr("scurta", self._epg_sel_texts(r)[0])

	def _epg_sel_long(self, r):
		return self._tr("lunga", self._epg_sel_texts(r)[1])

	def _epg_help(self, r):
		return C.epg_help_text(r) if hasattr(C, "epg_help_text") else u""

	def _ca_help(self, r):
		return C.ca_help_text(r) if hasattr(C, "ca_help_text") else u""

	def _epg_key(self, r):
		return C.epg_key_text(r, self._opts[0] if self._opts else "")

	# ------------------------------------------------------------ page 6: receiver

	def _box_name(self, r):
		return C.box_name()

	def _image_name(self, r):
		# ImageName,Short: without date in parentheses (bottom row of Pro menu: "HD Satelit 0.4.24" fits entirely).
		return C.image_name(scurt="Short" in self._opts)

	def _chipset(self, r):
		return C.chipset_text("NoCores" not in self._opts)

	def _cores(self, r):
		return C.cores_text() if hasattr(C, "cores_text") else u""

	def _has_temp(self, r):
		"""True when temperature can be read (HdsProcesor or a sensor): TEMPERATURE label only then."""
		return C.procesor_temperatura() is not None or C.temperature() is not None

	def _has_cpu_freq(self, r):
		return C.cpu_freq() is not None

	def _has_cpu_mod(self, r):
		return bool(C.procesor_camp("setata"))

	def _has_cpu_volt(self, r):
		return bool(C.procesor_camp("tensiune"))

	def _has_cpu_trepte(self, r):
		return bool(C.procesor_camp("trepte"))

	def _has_procesor(self, r):
		return any(C.procesor_camp(k) for k in ("setata", "tensiune", "trepte"))

	# ------------------------------------------------------------ CAM that decodes

	def _cam_name(self, r):
		"""CI module name (as provided by the module), "Others" when the image is decoded without a CI module, otherwise empty."""
		return C.cam_name(r)

	def _has_cam(self, r):
		"""True when CamName is not empty (CI module or "Others")."""
		return C.cam_source(r)[0] != ""

	# ------------------------------------------------------------ time (source with .event)

	def _event_times(self):
		"""(start, end, duration) in seconds, or None. _due is cleared here."""
		self._due = None
		ev = getattr(self.source, "event", None)
		if not ev:
			return None
		begin = int(ev.getBeginTime() or 0)
		dur = int(ev.getDuration() or 0)
		if begin <= 0 or dur <= 0:
			return None
		C.refresh_lang()
		return begin, begin + dur, dur

	def _minutes(self, n, sign=u""):
		return u"%s%d %s" % (sign, n, C.tr("unit_min"))

	def _remaining(self, r):
		t = self._event_times()
		if t is None:
			return u""
		begin, end, dur = t
		now = int(C._now())
		if now < begin:
			self._due = begin
			return self._minutes(dur // 60)
		if now > end:
			return self._minutes(0, u"+")
		rem = end - now
		self._due = now + rem % 60 + 1
		return self._minutes(rem // 60, u"+")

	def _elapsed(self, r):
		t = self._event_times()
		if t is None:
			return u""
		begin, end, dur = t
		now = int(C._now())
		if now < begin:
			self._due = begin
			return u""
		if now > end:
			return u""
		el = now - begin
		self._due = begin + (el // 60 + 1) * 60
		return self._minutes(el // 60, u"-")

	def _duration(self, r):
		t = self._event_times()
		return self._minutes(t[2] // 60) if t is not None else u""

	# ------------------------------------------------------------ boolean

	def _has_service(self, r):
		return r.info() is not None

	def _is_crypted(self, r):
		k = r.kind()
		return (k in DVB_KINDS or k == "record") and r.acces() == "criptat"

	def _is_fta(self, r):
		# "fta" only when known (now or remembered on the channel), not while sIsCrypted is still -1.
		return r.kind() in DVB_KINDS and r.acces() == "fta"

	def _is_sd(self, r):
		return 0 < self._height(r) < 720

	def _is_hd(self, r):
		return 720 <= self._height(r) < 1000

	def _is_fhd(self, r):
		return 1000 <= self._height(r) < 1500

	def _is_uhd(self, r):
		return self._height(r) >= 1500

	def _is_hd_any(self, r):
		return self._height(r) >= 720

	def _is_hdr(self, r):
		return not self._radio(r) and r.geti("sGamma") in (1, 2, 3)

	def _is_169(self, r):
		return not self._radio(r) and r.geti("sAspect") in C.ASPECT_WIDE

	def _is_43(self, r):
		return not self._radio(r) and r.geti("sAspect") in C.ASPECT_43

	def _is_51(self, r):
		return r.audio()[1] in C.MULTICHANNEL

	def _has_txt(self, r):
		return r.geti("sTXTPID") > 0

	def _has_sub(self, r):
		return r.subtitles() > 0

	def _has_hbbtv(self, r):
		return C.hbbtv_semnalat(r) is True

	def _hbbtv_rosu(self, r):
		return C.hbbtv_rosu(r)

	def _red_key_text(self, r):
		return C.rosu_text(r)

	def _has_tracks(self, r):
		return r.audio()[0] > 1

	def _is_radio(self, r):
		return r.info() is not None and self._radio(r)

	def _is_stream(self, r):
		return r.info() is not None and r.ref()["url"] and r.kind() != "dab_native"

	def _date_dvbi(self):
		try:
			from Components import HdsDvbIDate
			return HdsDvbIDate
		except ImportError:
			return None

	def _ref_dvbi(self, r):
		"""Program reference: from info or, when the stream has not started (a channel stopped on the country), the one started by navigation."""
		s = r.sref()
		if s:
			return s
		try:
			import NavigationInstance
			ref = NavigationInstance.instance.getCurrentlyPlayingServiceReference()
			return ref.toString() if ref is not None else u""
		except Exception:
			return u""

	def _has_dvbi(self, r):
		D = self._date_dvbi()
		if D is None:
			return False
		return bool(self._memo_dvbi(r, "are", lambda: D.areDvbI(self._ref_dvbi(r))))

	def _e_canal_iptv(self):
		"""Same IP reception for labels, values, and technical page."""
		try:
			# VIT2212A: during a service event, its common Reader
			what = self._what
			r = C.event_reader(self.source, what) if what is not None and C._event_reader[0] is what else C.Reader(self.source, None)
			return C.iptv_ref(r) is not None
		except Exception:
			return False

	def _via_internet(self, r):
		D = self._date_dvbi()
		if D is None:
			return False
		return bool(self._memo_dvbi(r, "prin", lambda: D.esteDvbI(self._ref_dvbi(r))))

	def _memo_dvbi(self, r, nume, fn):
		memo = getattr(r, "_memo", None)
		if memo is None:
			return fn()
		return memo("dvbi:" + nume, fn)

	def _dvbi_text(self, r):
		return u"DVB-I" if self._has_dvbi(r) else u""

	def _via_internet_text(self, r):
		D = self._date_dvbi()
		return _(D.T_PRIN_INTERNET).upper() if D is not None and self._via_internet(r) else u""

	def _via_internet_net(self, r):
		"""Network status instead of signal ("Cable internet: working"), while the channel runs via internet."""
		if not self._via_internet(r):
			return u""
		try:
			from Components import HdsStareRetea
			return HdsStareRetea.text_ajutor(HdsStareRetea.stare())
		except Exception:
			return u""

	def _is_file(self, r):
		return r.kind() in ("file", "record")

	def _is_dvbs(self, r):
		return self._etp(r)[1] == "s" and r.kind() in ("s", "record")

	def _is_dvbc(self, r):
		return self._etp(r)[1] == "c" and r.kind() in ("c", "record")

	def _is_dvbt(self, r):
		return self._etp(r)[1] == "t" and r.kind() in ("t", "record")

	def _is_t2mi(self, r):
		return r.is_t2mi()

	def _is_dab(self, r):
		return r.is_dab()

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['HdsInfo.__init__', 'HdsInfo._setup'])
