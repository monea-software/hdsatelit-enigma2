# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPortal.py: PORTAL key (KEY_WWW) from the bar and HbbTV status of the running channel.
#
# 0.2.8: when the channel has in AIT a HbbTV application to start, the key opens it DIRECTLY,
# like RED (Components/HdsHbbtvPornire.apasaRosu, with the same messages: timeshift, recording, memory, carousel). Otherwise
# (AIT not yet read, channel without HbbTV, no channel) the key opens the extensions list (Screens/PluginBrowser.py:
# HdsExtensii manager on the installed extensions tab), without any question, and puts over it, for TIMP_MESAJ_S seconds,
# what the receiver knows about HbbTV on the running channel. The message closes itself (or with OK / EXIT) and leaves the
# list on the screen. With HbbTV turned off from settings (config.plugins.hdsnavigator.hbbtv) no application starts:
# list and message text_oprit().
#
# HOW IT IS KNOWN: same source as the HbbTV display in the second bar and web page /tracks,
# Components/Converter/HdsCommon.hbbtv_semnalat, on the same HdsCommon.Reader: a kernel that reads the AIT
# (sHBBTVUrl) answers itself; the image kernel does not read it (lib/dvb/pmt.cpp does not traverse stream_type 0x05 /
# descriptor 0x6F), so the answer comes from the track database (Components/HdsPisteCanale.py, "hb"), written from
# the raw PMT at "Update channel tracks" or with the "Whole transponder" step of the collection. The key does not open a
# demux filter itself: raw reading from Python is not tested on HiSilicon (freezes in dvb_demux_release in the receiver's
# history). When the kernel says after PMT if AIT exists (stream_type 0x05 with descriptor 0x6F), hbbtv_semnalat reads
# it first, and "unknown" remains only until the channel's PMT is read.
#
# STATUSES (stare_hbbtv):
#   STARE_DA channel announces HbbTV (AIT in PMT or URL from kernel); STARE_NU
#   channel's PMT has been read and has no AIT; STARE_NU_STIU
#   DVB channel whose raw PMT has not been read yet; STARE_FARA_DVB
#   service is not a DVB channel with transponder in reference (stream via internet, file); STARE_FARA_CANAL
#   nothing is running (then the key opens only the list). Same
# statuses and same texts on the web page: HdsWebControl/portal_web.py (GET /api/portal).
#
# THREAD: everything runs on thread enigma2 when the key is pressed: one read from the base memory (one row unpacked) and
# two open screens, without disk and without network. The top part imports nothing from enigma2 (HdsCommon, navigation
# and screens are fetched late), so the module is tested on PC
# (test_portal.py).

from __future__ import absolute_import

STARE_DA = "da"
STARE_NU = "nu"
STARE_NU_STIU = "nu_stiu"
STARE_FARA_DVB = "fara_dvb"
STARE_FARA_CANAL = "fara_canal"
STARI = (STARE_DA, STARE_NU, STARE_NU_STIU, STARE_FARA_DVB, STARE_FARA_CANAL)

TIMP_MESAJ_S = 5
APLICATIE = "aplicatie"   # apasaPortal: channel's HbbTV application opened (or RED explained why not)


def _(text):
	"""Image translation (builtins._ set by Components/Language.py); on PC, text as is."""
	try:
		import builtins
		f = builtins.__dict__.get("_")
	except Exception:
		f = None
	if f is None or f is _:
		return text
	return f(text)


def _jurnal(text):
	print("[HdsPortal] %s" % text)


def _hc(C=None):
	if C is not None:
		return C
	from Components.Converter import HdsCommon
	return HdsCommon


def _navigatia(nav=None):
	if nav is not None:
		return nav
	try:
		import NavigationInstance
		return NavigationInstance.instance
	except Exception:
		return None


class _Sursa(object):
	"""What HdsCommon.Reader expects from a source: service and its reference (Reader.sref takes it from here when
	sServiceref comes empty)."""
	__slots__ = ("service", "serviceref")

	def __init__(self, service, serviceref):
		self.service = service
		self.serviceref = serviceref


def serviciul(nav=None):
	"""(running service, its reference as object, reference as text); None / None / "" when missing."""
	nav = _navigatia(nav)
	if nav is None:
		return None, None, ""
	try:
		service = nav.getCurrentService()
	except Exception:
		service = None
	try:
		ref = nav.getCurrentlyPlayingServiceReference()
	except Exception:
		ref = None
	text = ""
	if ref is not None:
		try:
			text = ref.toString() or ""
		except Exception:
			text = ""
	return service, ref, text


def este_dvb(ref_text):
	"""True for a DVB channel (satellite, cable, terrestrial): type 1, SID and transponder in reference, no path. Same
	rule as the track database key (HdsPisteCanale.transponder_din_ref)."""
	parti = (ref_text or "").split(":")
	if len(parti) < 10 or (len(parti) > 10 and parti[10]):
		return False
	try:
		if int(parti[0]) != 1:
			return False
		sid, tsid, onid, ns = [int(p or "0", 16) for p in parti[3:7]]
	except ValueError:
		return False
	return bool(sid and (tsid or onid or ns))


def stare_hbbtv(nav=None, C=None):
	"""Channel HbbTV status -> (status, hbbtv): hbbtv is True / False / None, as in
	HdsCommon.hbbtv_semnalat. A read error returns "unknown", not "no"."""
	service, ref, ref_text = serviciul(nav)
	if service is None:
		return STARE_FARA_CANAL, None
	try:
		C = _hc(C)
		v = C.hbbtv_semnalat(C.Reader(_Sursa(service, ref), None))
	except Exception as e:
		_jurnal("starea HbbTV: %s" % e)
		v = None
	if v is True:
		return STARE_DA, True
	if v is False:
		return STARE_NU, False
	if ref_text and not este_dvb(ref_text):
		return STARE_FARA_DVB, None
	return STARE_NU_STIU, None


def text(stare):
	"""Message on the TV (and web page) for a status."""
	if stare == STARE_DA:
		return _("Canalul are HbbTV. Apasă ROȘU sau Portal ca să pornești aplicația.")
	if stare == STARE_NU:
		return _("Canalul acesta nu are HbbTV.")
	if stare == STARE_FARA_DVB:
		return _("HbbTV există numai pe canalele din satelit, cablu sau antenă.")
	if stare == STARE_FARA_CANAL:
		return _("Nu rulează niciun canal.")
	# Simple phrase only: the message box lacks a secondary smaller text, and reading tracks from the channel list
	# ("Update channel tracks") is not yet tested on the receiver, so the message does not direct anyone there.
	return _("Încă nu știu dacă acest canal are HbbTV.")


def text_scurt(stare):
	"""Short value for the "HbbTV" row in the web panel ("Now on receiver"), lowercase, like adjacent panel
	values ("yes", "no")."""
	if stare == STARE_DA:
		return _("da")
	if stare == STARE_NU:
		return _("nu are")
	if stare == STARE_FARA_DVB:
		return _("numai pe satelit, cablu sau antenă")
	if stare == STARE_FARA_CANAL:
		return "-"
	return _("încă nu se știe")


def text_oprit():
	return _("HbbTV e oprit din setări (Setări navigator web).")


def hbbtv_pornit():
	"""Main "HbbTV" setting (Components/HdsHbbtv.hbbtv_pornit); without it, on (factory default, 09.11.2026)."""
	try:
		try:
			from Components import HdsHbbtv as H
		except ImportError:
			import HdsHbbtv as H
		return H.hbbtv_pornit()
	except Exception:
		return True


def _porneste_aplicatia(ecran):
	"""Channel's HbbTV application, as RED: 1 if opened (or stated why not possible), 0 when the channel has
	no application to start (AIT unread or no application)."""
	from Components import HdsHbbtvPornire
	return HdsHbbtvPornire.apasaRosu(ecran)


def apasaPortal(ecran, nav=None, C=None, porneste=None, pornit=None):
	"""PORTAL key in the bar: channel's HbbTV app, if it has one to launch (launches, implicitly
	_porneste_aplicatia; returns APLICATIE); otherwise the extensions list, without prompt, then overlay the channel's
	HbbTV message, which closes itself after TIMP_MESAJ_S seconds. Without a channel, only the list. Session.open catches
	a screen crash (handleScreenCrash) itself, so the message also appears when the list cannot be opened. launched:
	main setting HbbTV (default hbbtv_pornit())."""
	session = ecran.session
	cu_hbbtv = hbbtv_pornit() if pornit is None else bool(pornit)
	if cu_hbbtv:
		try:
			if (porneste or _porneste_aplicatia)(ecran):
				return APLICATIE
		except Exception as e:
			_jurnal("aplicatia HbbTV: %s" % e)
	stare, _hb = stare_hbbtv(nav, C)
	try:
		from Screens.PluginBrowser import PluginBrowser
		session.open(PluginBrowser)
	except Exception as e:
		_jurnal("lista extensiilor: %s" % e)
	if stare == STARE_FARA_CANAL:
		return stare
	from Screens.MessageBox import MessageBox
	session.open(MessageBox, text(stare) if cu_hbbtv else text_oprit(), MessageBox.TYPE_INFO, timeout=TIMP_MESAJ_S)
	return stare
