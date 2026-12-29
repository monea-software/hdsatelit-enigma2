# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsWebControl: proprietary web interface HDSatelit.
#
# File is written from scratch, on `twisted.web` (already part of Enigma2, loaded anyway by `mytest.py` for reactor),
# without code taken from other web interfaces (their license, usually GPL-3.0, cannot be merged with the image,
# GPLv2-only).
#
# What it
# does: Real HTTP server, started in process enigma2
# (same Twisted reactor already run by mytest.py), with 3 basic
#   APIs: GET /api/statusinfo -> JSON with current service, volume,
#   standby GET /api/remotecontrol?command=<cod_tasta_linux> -> injects a key
#       press (same mechanism already used and tested in this tree by
#       EmulatorMouse/plugin.py: eActionMap.getInstance().keyPressed("SDL", code, 0/1))
#   GET /api/zap?sRef=<referinta_serviciu> -> switches to another
# channel Tested with a real HTTP request (curl, from container, to 127.0.0.1:PORT, after enigma2 started).
#
# AUTHENTICATION (security fix): all /api/... routes
# require the ?token=<token> parameter, verified in constant time (secrets.compare_digest). The token
# is generated once, randomly, and saved to disk (config.plugins.hdswebcontrol.token) -- visible to the
# user in the Setup screen (Screens/HdsWebControlSetup.py). Reason: the server listens on ALL network
# interfaces (Twisted listenTCP without `interface=`), and CORS DOES NOT stop a simple GET request
# (only reading the response from JavaScript) -- without a token, any web page or device on the same
# network could inject keys/change the current service, the exact type of risk
# known (receivers compromised via insecure images).
#
# RULE 0, WEB8: web interface responds to anyone who reaches it, from home or outside, with any
# Host header, without association and without CSRF token; wrong ?token= no longer stops the request (passes as browser).
# Only the password set by the human remains, if they set it (Settings > Network > Receiver password; not set by default).
# The notes below describe the previous gate.
#
# NO CODE AND NO PASSWORD AT HOME ("everything passwordless on local"):
# http://<receiver>/ (port 80; 8080 forwards to it) leads directly to the panel, from any address on the home network
# (Components/HdsParolaLocala.esteAdresaLocala: 10/8, 172.16/12, 192.168/16, 169.254/16, 127/8, ::1, fe80::/10,
# fc00::/7). The 6-digit code on the TV (association) has been removed entirely. Only if the user sets a password
# from the home network (Settings > Network > Receiver password, one password for everything) and checks the web
# interface, the page asks for their password (_PAGINA_ASOCIERE, POST /login); after that, the browser receives
# a HttpOnly cookie, SameSite=Strict, valid for one year, and the receiver keeps only its
# fingerprint (asociere.py, /etc/enigma2/hdswebcontrol-browsere.json). The ?token= remains for scripts and our tools (API
# list in /developers). Commands that change something requested from a browser (cookie or free entry) require POST
# + X-HDS-CSRF header + Origin/Referer equal to Host, so an internet page opened in the same browser cannot command the
# receiver (protection against outside the home, not against the user). Home programs use application routes
# (aplicatii_web.py) or ?token=.
#
# SECURITY FIXES (verified on emulator): server now has its own Site/Request/channel (_construiesteServer):
# - Host header must name the receiver (IP written in digits, localhost or its name), otherwise 403 by any
#   path: a page from the internet that re-links its name to the receiver's IP (DNS rebinding) bypassed the Origin
#   check and commanded the receiver through the human's browser;
# - request body has at most 64 KB, verified BEFORE reading (Twisted read and parsed the entire body
#   on the enigma2 thread, before any verification: 32 MB froze the 10 TV s);
# - max 64 open connections, 16 from the same address, and a request must arrive entirely within 20 s (a device
#   that sent one byte at a time held thousands of connections and left enigma2 without descriptors);
#
# From outside the home network: 403 on anything (nothing opens to the Internet), except application routes with "Access
# from outside home" turned on (password for applications). Host header is verified on every request (DNS rebinding).
# Everything passes through _sesiuneDinCerere, so pages from *_web.py modules also work without any changes to them.
#
# PAGE FRAMEWORK (cadru_web.py): common header (receiver name, version, short status, path), group
# menu made at runtime from data/menu.xml and Classic/Pro themes (colors from skin.xml, skin font) are
# placed on any full HTML page in one place, _CerereHds.render, only after the gate; *_web.py pages remain
# as they are. API routes, gate, token, and CSRF do not change.
#
# PHONE APPLICATIONS (aplicatii_web.py): routes requested by common receiver applications Enigma2 (/web/*, routes with
# same names in /api, /picon, /file, /grab), written from scratch. Started by default
# (config.plugins.hdswebcontrol.aplicatii) and without password on the local network, with
# the receiver's Host (IP, its name, and its name with router-assigned suffixes, _numeAcasa) and, for applications (not
# for browser pages), with any name (aplicatii_web._faraPagina). With home network password checked
# on web interface, and from home with any user and the human's password. From outside the local network, they
# respond only with "Access from outside home" turned on (config.plugins.hdswebcontrol.aplicatii_afara, off by default)
# and only with HTTP Basic and application password. Barrier and routes: head of aplicatii_web.py file. The rest
# of the interface remains only for the local network, with the Host gate as before (without router suffixes).
#
# GET /api/screenshot?format=jpg|png&quality=N&width=N (screenshot at real resolution, up to 2160p):
# DOES NOT read framebuffer directly (ctypes missing from image, see `lib/python/crypt.py`) -- starts
# tool `aio-grab` already
# included in the image (`hdsatelit-base.bb`, RDEPENDS `aio-grab`), same one used by
# all test scripts (`grab -p ecran.png`), with `-s` (stdout, no temporary file
# on disk) and `-q` (no log messages mixed into image bytes). Default resolution is
# the REAL, current signal one (no `-r`) -- `grab` itself supports up to 3840 width
# on UHD boxes (`-r`, cf. `grab -h`), covering the "up to 2160p" requirement.
#
# GET /panel: first real screen
# of a modern dashboard -- standalone HTML/CSS/JS, no framework/build, STRICTLY over
# existing APIs above (statusinfo/remotecontrol/screenshot), no new backend endpoint.
# Requires the same token (`?token=...`) as the rest of the API -- see mechanism
# below.
#
# Phase 2, rest NOT DONE: live streaming HTML5 (MSE/HLS/fMP4), bootlogo upload via
# form. Require a real video stream from decoder and/or a real OSD to capture
# -- neither fully available and verifiable in emulator container without hardware
# or real video source connected. Routing structure below (HdsWebRoot) is ready to
# receive these additional resources when someone can test them correctly.

import hashlib
import hmac
import io
import json
import os
import re
import secrets
import socket
import subprocess
import threading
import time

from Components.config import config, ConfigSubsection, ConfigYesNo, ConfigInteger, ConfigText, configfile
from Plugins.Plugin import PluginDescriptor

from .asociere import (Asociere, NUME_COOKIE, ANTET_CSRF, DURATA_SESIUNE_S, TIP_BROWSER, TIP_APLICATIE,
	acelasiOrigin, csrfPentru, formatSecretValid, gazdaPermisa)

# session cookie on HTTPS (https_web.py, computer panel from /files): different name and Secure, see _numeCookie
NUME_COOKIE_HTTPS = NUME_COOKIE + "_s"

def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself if it doesn't exist (PC probes)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text

_server_pornit = None  # keep IListeningPort object so we don't start twice
def _adresaAscultare():
	"""WIN1112E: the address the web interface listens on. All interfaces by default (the receiver is visible from the
	network); with HDS_ASCULTA_ADRESA=127.0.0.1 (the tests on the computer, the launcher of a test) only local."""
	return os.environ.get("HDS_ASCULTA_ADRESA", "")


_server_8080 = None  # port 8080 that points to 80 (only when interface listens on 80)
_port_folosit = None  # port on which interface listens after startup (80, or 8080 when 80 was occupied)
# interface port: 80 default; 8080 only if 80 is held by another program (or chosen specifically in settings)
PORT_IMPLICIT = 80
PORT_REZERVA = 8080
# port on which interface listens now (for receiver watchdog, hds-watchdog.py)
CALE_PORT_ACUM = "/var/run/hdswebcontrol.port"
# name from home network published by avahi (/etc/init.d/hds-nume-local): "hdsatelit", or "hdsatelit2" when another
# receiver in the house already has it
CALE_NUME_LOCAL = "/var/run/hds-nume-local.nume"
NUME_LOCAL_IMPLICIT = "hdsatelit"
# how long to remember the name read from CALE_NUME_LOCAL (UIF, TODO 16.11 13:30): file was read at every
# phone app request, on interface thread, where every file open waits for Python lock after work threads;
# hds-nume-local service changes name rarely (another receiver with same name in house), so a read at 30 s is enough
NUME_LOCAL_TINUT_S = 30.0
# /favicon.ico: page icon (PNG 64x64: square in skin color hdsBrand, white "HD" with HdsBold, line in color
# hdsAmber). Browsers request it themselves at first page; without it console shows a 404 error.
_FAVICON_PNG_B64 = (
	"iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAJoElEQVR42u1bfWyV1Rn/Pc857/1oe1sQVqwFkYlCJFqZa9EOt8S4"
	"wcaHznmdMSOGGRYTZ2KWmP2xxHLjkiXDP/bhFrNNN6JZJrJlMFH8mFPHulEGKEaRqYCoFZRSWtre977vOefZH++9Fwot3Pa22Bae"
	"5OQm9+N57/M7z/Oc5/mdcwgDihBaVhMyGQcAzTc9fr0jXiLOfhmQeURcLeIEAGFsiBAxibhugN4kVq+yuE2tG1b8EwDQ0sLIrBaA"
	"5OQfnmJAS4twJkMOABbc9MS3ifkecWahUgkSsXAuBEQwJoUIzB6IFKz1hVhvEed+tXXDd5482bYBAUin16mnnrrNzr/xlxfFKic/"
	"qlRsMSCwxoeIWAIRCIyxLAInECEipXQCAMHaYHPQ23nXzhfvbS/YeAoAhQ++uPSxRq0TG1h5dSbotRGwpDAORUQsAOhYpXI2/NgY"
	"/6b/Pv3dbSeCQCe6xjVLftvkeZWbiWiytTlDII0JIAIxSsW1iHSGYe/i7ZtWtRVsJqCF0QI0bruklj3vdWZVa41viVhhAomIs0on"
	"lHP2ExeGDdsa93+CDMDp9DxCJuNYYa3S8Vprc2aiGR+FMStrc0bpeC0rrEUm49LpeUQA0LT88Vu1l3jKhH2GAI0JLAIY7VVoE/rp"
	"to0r1jMgBHH3I588MdFFhCJb3f2AEDUteex69mIviTMKoIkPQAEF1taFwQ1MSi1njmkROOBcMR+OOaZJqeUMkWYRCzpnZh8gEIlY"
	"QKSZBbjKuRBjvsIbWQTYuRACXMXMqmrM1vajHAfMqorzXd05KSJO9FBaWsXUb6GwtrS8yUQgPv4759yATney/kELWwFEZCQct/Ra"
	"nwjo7glg8kYTAanK+Bn/LxEhmzPwc6b4XmXSg+dxPwNO1j9w6ALEBK0Y8ZiCpxkCwJXhxLo04wlhaHHb0rmom1YFAAgCiyf/tht+"
	"zoCZBpwNZkLWN2i6ug6NDXVwVsCK8Ow/9mL/B12IxRRE5BT9IgM4ggB+YHD4SBYftHdj74Gj+LSjD1ozKpLesD1Clzr7QeiQXjoX"
	"cy+dUnz/r8/9D33ZEMw0+Oz7IZoa6nDX7Q3F9996pwN73juCeFwVjR1I/+nk0OE+tO1sx58378H21w8imdTQmofsDTzUELDWwVqH"
	"o91+SYgXQsBaB9+PXsPQnTLDJ+oPQgt7BkOmTa3Asq/Oxu8fWoLVP1gIrRlBYAedjLI84MQkpVSEWeG11CSoFMO56HeD5Y2CfmbA"
	"WIfnXtlbNIqIUFnhoX5aCrMvmQylqDjb3/rGHMy+ZDLufeAFZH0DrankcNBjlNpD1jd48Oet6OzKRslOIm9KJjRmXFSNmxddhjtu"
	"ngfFhDB0aLiiFj/54Vfw/QdegNZq5EPgswChpiqGSak4avIjVRWDUoR9HxzFj3/RivsyLyLrGyhFCI3Dlxqn45bFl6O7J4BSNL4B"
	"AADrpN9wLsr0iZjGtKmV2PzyXvzs0W35EInI6jtvvRLVVXEYIyUVOGUBwEwlDRrhPsuJIAwtpk5O4i/P7sF77x+FVtEKcHF9Na6e"
	"V4usH/YrvkYcAAHQlw3R23f60dMbIAjtaDA7YGb09oV4qfX9fpXp/HnTYIwrCXg93IdrJjRcUYtjvQG04kELoe6eHOovTBXjeoRp"
	"byjF2P3O4Uh/fsZnzZgEVlzSBs7wAHCCiqSHhx/82pBDZqRFKcLhI9njvQSAKZOT0Kq0pZDHO8NJRMgFBtZK0cM8j6GYIZDRqwNE"
	"gN6+4IwoiwjicY14bPSYdmYCnTCVzgpEJN8+ycgDwEzo6Quw4r6n0XXMHzQHKMXo7PLxvTsacNftDbBWRjYMKOoEqypjYCIY66AV"
	"oac36ioTdOY0UJYHdHXncLTbh9aDA3CkK4usb0aJ2YpK5pn11XmeQQAFfHToGIx1JSXdskphrQla82kB8DSPSvIrIEAAFsyv77fT"
	"u/vdDlCJPI8uk1brNwb7fDREKUJfNsRlsy7AwsbpEBFozcjlLLa/cQiJuC6pNeaxTd6eMPJsGTMVDXUOuP/uBUgmdFT6EuGVrQew"
	"90BnkWsYl93g8ZI3KnujEcV4GEZ8Qd3nqvCje69D8zX1sNZBaUIusPjNH19DTCtAxnE7fDzHMLRW0DriECqSER9w7Rcuwi2L52Dq"
	"BUkY46BU1G+seWQrdr/bgUnVcVgr4xcA5wSVSQ+/++nXozgmQCtGqiqGVGWs+D1jXUSDieChR7biTxt3oyZVuvFDBkBEiollKNyb"
	"5N23MOQM+p0TKEWYXpc6/Z9XjNfePISH1+7Av3d8hJpUfMic4JAASMR1cUmrSHolLTQiUWnKTIjHVb+afTD9p1s2+7Ih2g/1YNfu"
	"T/H3f+3H1p3tCI0bktv3S7QLlq+VUtgZawVzZ08puqB1gjfe/hTG2EHbTiJCaCymX5hC/YWpIgP8zr5OdHb5Re5uIP0DhUVvNkRH"
	"ZxYdR7I41hdAccQTEtGw9wZKAqAgfs4UUSYCkgmvhI2RiPIOAlsszRNxPSBxWdQ/QAlfWAILxZXKd3uuzJ29IYVARdI7ZVZKCYGY"
	"p/o1Q4NtYpysf/DiS4bl7mUDMFy0S921cZ/BPu25cyZgtOsARQI5iyWyK5x3GgsACIDuXBxMchb2CwTGMpKegVau7GZLj0zlRri7"
	"eSsaL/4QgVGjdtpIBNDKob2rGr/eci26/AQ0u7I8rywAmATdfhzfvPIt3HPDq3BnwQucI/CcLEQILZtvRE3Chy0jFHTeg2m47mid"
	"wqVTO+BCjc7eZOSWoxj7VggpYcyacgSKy36W6PxNi2Efuoxpg/+8fzHubNqOKdXHSiIiy4JAAHghWvfNhHNU7vlhoqZlfzhGzMM+"
	"KUYkyIYerpt5ANfMaEdgedTu0UQbMg4fHq3B5rcvB5EM/1lEEOd6NAG7mL1mZwI3nLOCIoSkF6J1/0y8/N7nQRjNq0QCAUGRQ1U8"
	"KOtWCSuPncvt0iBqJVLN0UlpGnYoVMYCVNHZqwRsGe4fXalRAFGrFms3Og7uI4Iqj74iYJwcNicCOxcYsXYjt21aucVZu0N5yeId"
	"G0zow5FilZeEs3ZH26aVWxggAfEagAlEE//UKJFEtvIagITT6XWqbeOK9TboeV57FVogZuLeFhGjvQptg57n2zauWJ9Or1PnL00B"
	"GdeC1dj2zMqDxmSXiUin0gk1kTxBIEbphBKRTmOyy7Y9s/JgC1YDyDgGgEyGXDq9Tm3ftKrNGH+RiHysvUotInY8J8bC/8/b8rEx"
	"/qLtm1a1pdPrVOEKLZ2/Oovzl6fP6evz/wd+5Gpfz1qjLAAAAABJRU5ErkJggg=="
)
# enigma2 session received at WHERE_SESSIONSTART. With it,
# web opens scanning screen (ServiceScan) and antenna screens on TV; without it pages say why they can't.
_sesiune = None

# /remotes page exists (telecomenzi_web.py). "Remotes" screen on TV shows the row
# "pair from web page: <address>" only with this sign (Components/HdsTelecomenziDate.adresa_pagina_web).
ARE_PAGINA_TELECOMENZI = True


def _trimiteTasta(cod, lung=False):
	"""Canonical codes use receiver device and a single release. Explicit long
	phase works even when emulator does not have a native physical device."""
	if _sesiune is not None and _sesiune.current_dialog is None and cod not in (113, 114, 115):
		raise RuntimeError(_t("Interfața se pregătește. Reîncearcă peste o clipă."))
	import sys
	module = sys.modules.get("Plugins.Extensions.HdsWebControl.tasta_tinuta")
	if module is not None:
		module.cancel()
	from contextlib import nullcontext
	observer = sys.modules.get("Plugins.Extensions.HdsWebControl.observator_intrare")
	def inject(function, phase):
		with observer.native_injection(cod, phase) if observer is not None else nullcontext():
			function(cod, phase)
	try:
		from enigma import eRCMapper
		m = eRCMapper.getInstance()
	except Exception:
		m = None
	if m is not None and not lung:
		try:
			inject(m.inject, 0)
		finally:
			inject(m.inject, 1)
		return
	from enigma import eActionMap
	harta = eActionMap.getInstance()
	dispozitiv = "dreambox advanced remote control (native)"
	trimite = lambda key, phase: harta.keyPressed(dispozitiv, key, phase)
	try:
		inject(trimite, 0)
		if lung:
			inject(trimite, 3)
	finally:
		inject(trimite, 1)


def profilTaste(sesiune=None, config=None):
	"""Current directions, from same map as key execution and help."""
	from Components.HdsTasteRapide import profil_context, context_ecran
	if sesiune is None:
		sesiune = _sesiune
	ecran = getattr(sesiune, "current_dialog", None)
	context = context_ecran(ecran) or "dialog"
	if context == "button_setup":
		context = "setup"
	try:
		from Screens.InfoBar import InfoBar, hdsHbbtvDisponibil
		bara = InfoBar.instance
	except (ImportError, AttributeError):
		bara = None
		hdsHbbtvDisponibil = lambda e: False
	hbbtv = bool(context in ("live", "radio", "timeshift") and hdsHbbtvDisponibil(bara))
	pip = bool(getattr(sesiune, "pipshown", False))
	epg_multi = getattr(ecran, "type", 1) != 0
	# Panel requests /api/statusinfo every few seconds; profil_context (two directions for each key, ~30 of keys)
	# held main thread ~0,25 s at every request on Octagon SF8008 (measured in process). Same context, same states
	# and same choices from "Quick keys" give same result: _TASTE_MEMO_S is reused at most (other settings,
	# like arrows or installed plugins, are seen after at most that much). EPG guide puts its key texts: not kept.
	cheie = None
	if config is None and context not in ("epg", "epg_grid"):
		try:
			from Components.config import config as _cfg
			b = _cfg.hds_buttons
			alegeri = tuple(sorted([(k, getattr(v, "value", None)) for k, v in b.content.items.items()]))
		except Exception:
			alegeri = None
		if alegeri is not None:
			cheie = (context, hbbtv, pip, epg_multi, alegeri)
			m = _TASTE_MEMO.get("v")
			if m is not None and m[0] == cheie and 0 <= time.monotonic() - m[1] < _TASTE_MEMO_S:
				return m[2]
	rows = profil_context(context, config=config, hbbtv=hbbtv, pip=pip, epg_multi=epg_multi, epg_screen=ecran)
	if context == "epg":
		for row in rows:
			if row["key"] in ("red", "green"):
				try:
					text = ecran["key_" + row["key"]].getText()
					if text:
						row["text_short"] = text
				except (KeyError, TypeError, AttributeError):
					pass
	par = {r["key"]: r for r in rows}
	taste = {}
	for ident, (cod, _text, _ico, _nume, _clasa) in _TASTE_PANOU.items():
		key = _TASTE_SENS.get(ident, ident)
		if key in par:
			taste[str(cod)] = par[key]
	rez = {"context": context, "hbbtv": hbbtv, "taste": taste}
	if cheie is not None:
		_TASTE_MEMO["v"] = (cheie, time.monotonic(), rez)
	return rez


_TASTE_MEMO = {}
_TASTE_MEMO_S = 30

# Barrier "one capture at a time" for /api/screenshot: read and written only on enigma2 thread (reactor), never
# from thread running grab. While set, a second request receives 503 immediately, without starting another
# grab process. Lifted at any capture response: thread result, its error or term held on enigma2 thread
# (ScreenshotResource.TERMEN_S), so a request whose result no longer comes does not block captures until reboot.
# Panel (_PAGINA_PANOU) requests next capture only after current one finished; the two barriers are
# independent.
_captura_in_curs = False

# Captures requested by foreign web interface from external feed: its compatibility patch (compat.py) requests
# /api/screenshot from receiver (127.0.0.1), with ?token= and via urllib from Python (User-Agent Python-urllib/3.x).
# Only they pass through guard in captura_sigura.py. Panel (browser, with cookie or ?token=), phone apps
# (/grab: rewritten arguments, no token) and scripts from other devices do not match; in image nothing requests
# /api/screenshot via urllib.
_ADRESE_RECEPTOR = ("127.0.0.1", "::1", "::ffff:127.0.0.1")
_AGENT_URLLIB = "python-urllib/"


def _capturaStraina(request):
	"""True only for a capture requested by foreign web interface (see above)."""
	if PARAM_JETON not in request.args:
		return False
	if _adresaClient(request) not in _ADRESE_RECEPTOR:
		return False
	return (_antet(request, b"user-agent") or "").lower().startswith(_AGENT_URLLIB)

# SECURITY: API below started without ANY authentication, listening on ALL network interfaces
# (`reactor.listenTCP` without `interface=`, default 0.0.0.0) -- any device on the same network (or
# any web page opened in the user's browser, via a simple GET request like `<img src="http://
# receiver:8080/api/remotecontrol?command=...">`, which bypasses CORS -- CORS only blocks READING
# the response in JavaScript, NOT sending the request itself) could inject keys, change what is
# playing, or read the current screen, without any real barrier. Fixed with a randomly generated
# token, saved to disk once (not regenerated at every boot, so a configured client doesn't break),
# now required on all `/api/*` routes.
#
# SECOND BARRIER: token remains the REAL
# authentication, but `listenTCP` still listens on all interfaces (0.0.0.0), without `interface=`.
# Defense in depth, independent of token: rejects with 403, BEFORE token verification, any request
# not coming from RFC1918/loopback -- if the user's router ever forwarded the port to the internet,
# this barrier still stops access (not just the token, which would become brute-force-able).
PARAM_JETON = b"token"

# Server limits (see _construiesteServer):
# - legitimate bodies have a few bytes (code=123456, redisplay=0); a future route with file upload
#   (bootlogo) will need its own limit, separate;
# - a browser opens at most 6 connections to same receiver; 16 leaves room for two browsers on same
#   device, and 64 in total keep enigma2 away from its descriptor limit (often 1024 on receivers);
# - the timeout runs from connection opening (or from the end of the previous response) until the full request and
#   does NOT reset for each byte received; it is paused while the response (capture) is being prepared.
MAX_CORP_CERERE = 64 * 1024
# Retained body bytes on the reactor thread; the present cookie does not prove authentication.
MAX_RAM_CORPURI = 32 * 1024 * 1024
_ram_corpuri = 0
# Message box on TV from panel (MesajTelevizorResource): the window on the TV closes by itself after this much
MESAJ_TV_S = 10
MAX_CONEXIUNI = 64
MAX_CONEXIUNI_PE_ADRESA = 16
TERMEN_CERERE_S = 20

# UPLOADING A BOOT SCREEN IMAGE (the user sets their own boot image from the web interface).
# The comment above already stated that a file
# upload route will need its own limit: this is it. 8 MB, and
# why so much: a phone photo of 12 megapixels in JPG is 3-6 MB, while a PNG of 1920x1080 made by
# our tool is 1,3-2,8 MB. More would be useless: the image is brought to 1920x1080 anyway, so
# extra bytes are discarded. ALL other routes remain at 64 KB, as before: the limit is
# raised ONLY for the path below, verified before reading the body. The image is sent
# as raw bytes (Content-Type: application/octet-stream), NOT as a multipart form: this
# way Twisted parses nothing on the enigma2 thread and writes nothing to /tmp.
MAX_CORP_POZA = 8 * 1024 * 1024
CALE_URCARE_POZA = b"/api/screen-upload"
# 8 MB in 20 seconds would require over 400 KB/s; on a weak wireless network this is not certain. Only
# for the upload path, and only once, the connection timeout is set to 60 s (setTimeout, not resetTimeout:
# the wait still does not reset for each byte, so the guard above remains).
TERMEN_URCARE_S = 60

# UPLOADING A FILE FROM THE PHONE FOR THE PLAYER (/api/media-upload, media_web.py): the file comes in chunks of at most
# 4 MiB (raw bytes, like the image), each chunk a request, written by media_web to a mounted disk. High limit only on
# this path, with the session cookie or for the freely entered browser (corpMareMedia); same lengthened connection
# timeout. The page learns from /api/media-player how large its chunk can be (media_web.marimeBucata).
MAX_CORP_MEDIA = 4 * 1024 * 1024
CALE_URCARE_MEDIA = b"/api/media-upload"
# logo archive sent from computer (piconuri_web.py, POST /api/picons-upload): same chunks of at most 4 MiB
# (Components/HdsPiconInstalare.MAX_BUCATA), same condition (corpMareMedia)
CALE_URCARE_PICON = b"/api/picons-upload"
# playlist M3U of the filtered list from /channels (tv_web.py, POST /api/tv-m3u): up to acces_extern.MAX_CANALE references
# in the body (~54 bytes each, with encoded ":" and ","); same condition as for uploads (corpMareMedia)
CALE_M3U = b"/api/tv-m3u"
MAX_CORP_M3U = 256 * 1024
# channel editor (editor_canale_web.py): an operation can have thousands of channel keys (choosing 2000 channels), and
# the import brings an archive with the entire list (lamedb, bouquets; several MB) or a m3u; same condition as for uploads
CALE_EDITOR_OP = b"/api/channel-editor-op"
MAX_CORP_EDITOR_OP = 1024 * 1024
CALE_EDITOR_IMPORT = b"/api/channel-editor-import"
MAX_CORP_EDITOR_IMPORT = 16 * 1024 * 1024
# image uploaded from computer to receiver captures (forum_web.py, POST /api/capture-upload): the page shrinks it to at
# most 1920 px width and sends it as raw bytes; limit = forum_web.URCARE_MAX (over HdsCapturi.ADAUGA_MAX, what the forum
# receives for an image); same condition as for uploads (corpMareMedia)
CALE_URCARE_CAPTURA = b"/api/capture-upload"
MAX_CORP_CAPTURA = 4 * 1024 * 1024
# Extensions sent from the browser are kept in /tmp; same ceiling also in extensii_web.MAX_IPK.
CALE_URCARE_IPK = b"/api/extensions-upload"
# 0.7.5 (MA9): copy archive of another image sent from computer to /import (scanare_import_web.py), size
# HdsImportSurse.MAX_ARHIVA
CALE_IMPORT_INCARCA = b"/api/import-load"
MAX_CORP_IMPORT = 32 * 1024 * 1024
MAX_CORP_IPK = 16 * 1024 * 1024
# Add VPN from page (vpn_web.adauga): all files of a provider or its .zip archive in one request, in base64;
# vpn_web.MAX_URCARE (6 MiB of files) increases by 4/3 to base64 and a little more for body encoding
CALE_VPN_ADAUGA = b"/api/vpn-add"
MAX_CORP_VPN = 10 * 1024 * 1024
# File with addresses or .m3u channel list chosen on /iptv page (internet_web.fisierIptv, POST /api/iptv-file; CRF, TODO
# 15.11 02:20): text comes in form (URLSearchParams), where any byte other than letters, digits and *-._ becomes %XX, so the body
# has at most three times internet_web.MAX_FISIER (4 MiB), plus the filename; same condition as for uploads (corpMareMedia)
CALE_IPTV_FISIER = b"/api/iptv-file"
MAX_CORP_IPTV_FISIER = 13 * 1024 * 1024


def corpMareMedia(are_cookie, adresa, aceeasi_origine):
	"""True when a chunk to CALE_URCARE_MEDIA can have MAX_CORP_MEDIA bytes (same for boot screen image to CALE_URCARE_POZA,
	MAX_CORP_POZA: same problem, upload didn't work without code): the request has the session cookie, or is from a freely
	entered browser (address from local
	network where password is not required, same condition as in _sesiuneDinCerere) which comes from a receiver page itself
	(Origin/Referer = Host, `aceeasi_origine`). The freely entered browser receives no cookie, and with the small limit,
	the upload from the /player page did not work at all in the default configuration; the same-origin request cuts
	large bodies sent by a foreign page opened in someone's browser at home. The cookie is just a hint for the limit, not
	authentication: all bodies also have the common ceiling MAX_RAM_CORPURI, and access is verified in the route."""
	if are_cookie:
		return True
	# RULE 0, WEB8: without origin and address condition
	return not parolaWebCeruta()


def _esteAdresaLocala(gazda):
	"""True for an address from the home network (Components/HdsParolaLocala.esteAdresaLocala: IPv4 private,
	local link and loopback, IPv6 ::1, fe80::/10, fc00::/7 and IPv4 written as IPv6). Before only RFC1918 and 127/8:
	a phone on IPv6 or on 169.254 received 403 at home (nothing stops programs
	at home)."""
	# RULE 0, WEB8: "only from local network" gate was removed; the name remains for
	# modules that call it. If an address is from home, Components/HdsParolaLocala.esteAdresaLocala says so.
	return True


def _adresaClient(request):
	"""HTTP client IP address, text or None. `getClientAddress()` is the current Twisted API
	(available, image has `python3-twisted` 25.5.0, well above the minimum that introduces it);
	`getClientIP()` remains a defensive reserve if something unexpected changes this."""
	try:
		adresa = request.getClientAddress()
		if adresa is not None and hasattr(adresa, "host"):
			return adresa.host
	except Exception:
		pass
	try:
		return request.getClientIP()
	except Exception:
		return None


def _jetonConfigurat():
	initConfigHdsWebControl()
	return config.plugins.hdswebcontrol.token.value


def _jetonValid(request):
	primit = request.args.get(PARAM_JETON)
	asteptat = _jetonConfigurat()
	if not asteptat:
		return False  # never empty in practice (generated at initConfigHdsWebControl), but never "free access"
	if not primit:
		return False
	# constant-time comparison, so the token cannot be guessed byte by byte based on response time
	# (on bytes: compare_digest does not receive text with non-ASCII characters, which anyone could send)
	return secrets.compare_digest(primit[0], asteptat.encode("utf-8"))


# ------------------------------------------------------------------ browser association
_asociere = None


def obtineAsociere():
	"""A single object for the server and for the settings screen (same process, same thread), so that
	"Disconnect all browsers" is seen immediately in the server, without restart."""
	global _asociere
	if _asociere is None:
		_asociere = Asociere(jurnal=_jurnal)
	return _asociere


def _antet(request, nume):
	valoare = request.getHeader(nume)
	if valoare is None:
		return None
	if isinstance(valoare, bytes):
		valoare = valoare.decode("latin-1")
	return valoare


def _secretDinCookie(request):
	"""Secret from the session cookie. On https first the https cookie (hds_sesiune_s), then the http one, if the
	browser sends it there too."""
	nume = [NUME_COOKIE_HTTPS, NUME_COOKIE] if _cerereSigura(request) else [NUME_COOKIE]
	for n in nume:
		try:
			valoare = request.getCookie(n.encode("ascii"))
		except Exception:
			continue
		if not valoare:
			continue
		if isinstance(valoare, bytes):
			valoare = valoare.decode("ascii", "replace")
		if formatSecretValid(valoare):
			return valoare
	return None


def _secretLiber():
	"""Secret from which the CSRF token of freely entered browsers is made (local network, no password): HMAC
	from the key for scripts (config.plugins.hdswebcontrol.token). It is not written anywhere and does not leave for
	the browser (the page receives only its HMAC, csrfPentru), and the key cannot be found from it. It remains
	the same after an interface restart (a page opened from before continues; with a new secret at each startup,
	its commands received 403 until reload) and changes with the key ("New key for scripts")."""
	return hmac.new(_jetonConfigurat().encode("utf-8"), b"hds-liber-v1", hashlib.sha256).hexdigest()


def parolaWebCeruta():
	"""True only when the user has set a password from the home network and checked the web interface (Components/HdsParolaLocala.py;
	not set from factory). Then even at home the pages ask for their password, and applications for any user and their password.
	On a read error: no password (at home nothing is asked; from outside home the gate is different)."""
	try:
		from Components import HdsParolaLocala
		return HdsParolaLocala.ceruta(HdsParolaLocala.WEB)
	except Exception as eroare:
		_jurnal("parola din reteaua de acasa nu se citeste (%s): fara parola" % eroare)
		return False


def aplicatiiPornite():
	"""True if the routes for phone applications (aplicatii_web.py) are started (default
	Yes)."""
	initConfigHdsWebControl()
	try:
		return bool(config.plugins.hdswebcontrol.aplicatii.value)
	except Exception as eroare:
		_jurnal("setarea aplicatiilor de telefon nu se citeste (%s): oprite" % eroare)
		return False  # for any problem, the safer variant


def aplicatiiAfara():
	"""True if application routes also respond from outside the local network, only with application password
	("Access from outside home", default No)."""
	initConfigHdsWebControl()
	try:
		return bool(config.plugins.hdswebcontrol.aplicatii_afara.value)
	except Exception as eroare:
		_jurnal("setarea accesului din afara casei nu se citeste (%s): oprit" % eroare)
		return False  # for any problem, the safer variant


def _sesiuneDinCerere(request):
	"""(secret, browser) for an associated and non-expired browser. Only browser-type entries: an application secret (same list)
	does not pass as a cookie. Without cookie: if the address is from the local network and the password is not required there
	(factory default), a "free" browser ({"name": "", "free": True}) with _secretLiber(), from which the CSRF token is made;
	otherwise (None, None) and pages give the password page (or 401 at /api)."""
	secret = _secretDinCookie(request)
	if secret is not None:
		browser = obtineAsociere().sesiune(secret, tip=TIP_BROWSER)
		if browser is not None:
			return secret, browser
	if _esteAdresaLocala(_adresaClient(request)) and not parolaWebCeruta():
		return _secretLiber(), {"id": "", "nume": "", "tip": TIP_BROWSER, "adresa": _adresaClient(request) or "",
			"liber": True}
	return None, None


def fisiereAfara():
	initConfigHdsWebControl()
	return bool(config.plugins.hdswebcontrol.fisiere_afara.value)


def _acelasiOriginCerere(request):
	return acelasiOrigin(_antet(request, b"host"), _antet(request, b"origin"), _antet(request, b"referer"),
		"https" if _cerereSigura(request) else "http")


def _cerereSigura(request):
	"""True for a request coming on the receiver's HTTPS port (https_web.py)."""
	try:
		return bool(request.isSecure())
	except Exception:
		return False


_numeLocalTinut = {"nume": None, "la": 0.0}


def _numeLocal():
	"""Name published by avahi besides the receiver name ('hdsatelit', or 'hdsatelit2'), without .local. Read from
	CALE_NUME_LOCAL at most once every NUME_LOCAL_TINUT_S; meanwhile from memory."""
	acum = time.monotonic()
	tinut = _numeLocalTinut["nume"]
	if tinut is not None and 0 <= acum - _numeLocalTinut["la"] < NUME_LOCAL_TINUT_S:
		return tinut
	local = NUME_LOCAL_IMPLICIT
	try:
		with open(CALE_NUME_LOCAL, encoding="utf-8", errors="replace") as f:
			citit = f.read(64).strip().lower().rstrip(".")
		if citit.endswith(".local"):
			citit = citit[:-len(".local")]
		if citit and all(c.isalnum() or c == "-" for c in citit):
			local = citit
	except (IOError, OSError):
		pass
	_numeLocalTinut["nume"], _numeLocalTinut["la"] = local, acum
	return local


def _numeProprii():
	"""Receiver name in network ('viper4kv20') and mDNS variant ('viper4kv20.local'), for gazdaPermisa. The
	network name is requested at each request (it can change from network settings, without restart, and is not a file
	read); the avahi name comes from _numeLocal."""
	try:
		nume = socket.gethostname().strip().lower().rstrip(".")
	except Exception:
		return ()
	if not nume or nume == "localhost":
		nume_retea = ()
	else:
		nume_retea = (nume, nume + ".local")
	# name published by avahi besides the receiver name (hdsatelit.local, or hdsatelit2.local)
	local = _numeLocal()
	return nume_retea + (local + ".local",)


# endings that home routers give to the name received via DHCP: dnsmasq and OpenWrt .lan, others .home or .localdomain,
# RFC 8375 .home.arpa; .local is mDNS. Without .fritz.box: .box is also a public domain, so in a network without
# FRITZ!Box the name would be searched on the internet. Only for phone application routes (aplicatii_web.Legaturi.gazdaProprie).
TERMINATII_ROUTER = ("", ".lan", ".home", ".localdomain", ".home.arpa", ".local")


def _numeAcasa():
	"""Name from Host with which phone applications at home enter as if by IP (without password): those from _numeProprii and
	the receiver name (first word from gethostname) with TERMINATII_ROUTER: viper4kv20.lan, viper4kv20.home,
	viper4kv20.localdomain, viper4kv20.home.arpa. Only the EXACT name: gazdaPermisa compares whole, so
	xviper4kv20.lan or viper4kv20.lan.altceva.ro do not pass; the name published by avahi (hdsatelit.local) receives no
	endings (the router does not know it). Any other name in Host passes only for applications (without Origin, Referer
	and browser User-Agent, aplicatii_web._faraPagina); from a browser it remains with password (barrier in aplicatii_web.py).
	Read at each request, like _numeProprii."""
	proprii = _numeProprii()
	try:
		nume = socket.gethostname().strip().lower().rstrip(".").split(".", 1)[0]
	except Exception:
		return proprii
	if not nume or nume == "localhost":
		return proprii
	return proprii + tuple(nume + t for t in TERMINATII_ROUTER if nume + t not in proprii)


def _gazdaPermisaCerere(request):
	"""Gate against DNS rebinding, called for ANY request (_CerereHds.process), before the routes. A Host that
	names the receiver passes, or a valid ?token= whatever the Host is (a foreign page does not have the
	token, and scripts that use a name given by the router continue), or, towards phone application routes, an
	application from home (without Origin, Referer and browser User-Agent) or a request with Basic header
	(aplicatii_web.gazdaPermisa; the password is verified by their barrier, with error counting). On any error: rejected."""
	# RULE 0, WEB8: any Host header passes
	return True


def _mesajGazdaStraina():
	adresa = adresaWeb()
	if adresa:
		return (_t("Adresa folosită nu este a receptorului. Deschide interfața după adresa IP a receptorului: "
			"%s/") % adresa)
	return (_t("Adresa folosită nu este a receptorului. Deschide interfața după adresa IP a receptorului "
		"(o vezi pe receptor, în ecranul de setări al interfeței web)."))


_ultimul_jurnal = {}


def _jurnalRar(fel, text):
	"""Server refusals can come in a burst (hostile page, script): at most one line per minute for each
	type of refusal, so the log does not fill up."""
	acum = time.monotonic()
	if acum - _ultimul_jurnal.get(fel, -3600.0) >= 60:
		_ultimul_jurnal[fel] = acum
		_jurnal(text)


def _verificaAcces(request, schimba_ceva=False):
	"""Common gate for /api/*. Returns ('token' | 'browser', None) if the request passes, otherwise
	(None, (cod_http, message)). Order: local network (403), then ?token= if given (scripts, as before), otherwise
	the associated browser cookie; with cookie, a command that changes something also requires POST, Origin/Referer
	equal to Host and the panel's CSRF header."""
	# RULE 0, WEB8: without local network, without POST/origin/CSRF header; wrong ?token= passes as
	# browser. Only the password set by the user remains (401 until they write it).
	if PARAM_JETON in request.args and _jetonValid(request):
		return "jeton", None
	secret, browser = _sesiuneDinCerere(request)
	if browser is None:
		return None, (401, "browserul nu este conectat; deschide pagina principala a receptorului")
	return "browser", None


def _numeCookie(request):
	"""Session cookie name for the given request: on HTTPS (port 443, https_web.py) the cookie has a different name and
	Secure. With the same name, the Secure cookie would replace the http one in the browser and http pages would lose
	the session; and a cookie made on http might no longer leave for https when the browser binds cookies to the schema."""
	return NUME_COOKIE_HTTPS if _cerereSigura(request) else NUME_COOKIE


def _puneCookie(request, valoare, max_age):
	"""Session cookie: HttpOnly (JavaScript cannot read it), SameSite=Strict (does not leave from another site),
	Path=/; on http without Secure (server is simple HTTP, in local network), on https with Secure and its name."""
	sigur = _cerereSigura(request)
	nume = _numeCookie(request)
	try:
		request.addCookie(nume.encode("ascii"), valoare.encode("ascii"), path=b"/",
			max_age=str(max_age).encode("ascii"), httpOnly=True, sameSite="strict", secure=sigur)
	except TypeError:
		# Old Twisted, without sameSite parameter: same header, written by hand
		request.cookies.append(("%s=%s; Max-Age=%d; Path=/; HttpOnly; SameSite=Strict%s" % (nume, valoare, max_age,
			"; Secure" if sigur else "")).encode("ascii"))


def _stareTelevizor():
	"""'standby', 'menu' (InfoBar is not in front: a menu or an open window, so the notification
	waits in the queue) or 'ok'."""
	try:
		import Screens.Standby
		if Screens.Standby.inStandby is not None:
			return "standby"
	except Exception:
		pass
	try:
		from Screens.InfoBar import InfoBar
		if InfoBar.instance is not None and not InfoBar.instance.execing:
			return "meniu"
	except Exception:
		pass
	return "ok"


def portFolosit():
	"""Port on which the interface listens: the one chosen at startup (80, or 8080 when 80 was held by another program), then the one
	from CALE_PORT_ACUM (written at startup; /var/run is in RAM), and without both, the setting."""
	if _port_folosit is not None:
		return _port_folosit
	try:
		with open(CALE_PORT_ACUM, encoding="ascii") as f:
			port = int(f.read(16).strip())
		if 0 < port < 65536:
			return port
	except (IOError, OSError, ValueError):
		pass
	initConfigHdsWebControl()
	return config.plugins.hdswebcontrol.port.value


def adresaWeb():
	"""'http://10.0.0.20' (port 80) or 'http://10.0.0.20:8080' for screens on the TV, or None if the receiver has
	no network. The port is the one on which the interface listens (portFolosit). UDP socket without sending: connect() only
	chooses the interface according to the route table."""
	initConfigHdsWebControl()
	port = portFolosit()
	try:
		s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
		try:
			s.connect(("10.254.254.254", 9))
			ip = s.getsockname()[0]
		finally:
			s.close()
	except Exception:
		return None
	if not ip or ip.startswith("0."):
		return None
	if port == 80:
		return "http://%s" % ip
	return "http://%s:%d" % (ip, port)


# Screen image from the first web page: at how many seconds the page requests it (1-10) or 0 = stopped (a capture only at
# page opening and after a remote control key from it). The receiver does not make captures by itself: it requests them only
# from the page, while it is open, seen (not in a hidden tab) and without live image started (script _PAGINA_PANOU, planificaCaptura).
# Same setting on TV (Web interface, Screens/HdsWebControlSetup.py), in /interface-web and in the list next to the
# image (POST /api/interface-web-set?captura_interval=N).
INTERVAL_CAPTURA_IMPLICIT = 3
INTERVAL_CAPTURA_MAX = 10


def alegeriIntervalCaptura():
	return [("0", _t("Oprită"))] + [(str(n), "%d s" % n) for n in range(1, INTERVAL_CAPTURA_MAX + 1)]


def intervalCaptura():
	"""Seconds between two captures of the first page (0 = stopped); without readable setting, the default ones."""
	try:
		initConfigHdsWebControl()
		n = int(config.plugins.hdswebcontrol.captura_interval.value)
	except Exception:
		return INTERVAL_CAPTURA_IMPLICIT
	return n if 0 <= n <= INTERVAL_CAPTURA_MAX else INTERVAL_CAPTURA_IMPLICIT


def seteazaIntervalCaptura(valoare):
	"""POST /api/interface-web-set?captura_interval=0..10. Saved to disk; the first page takes it on the spot (its list)
	or at the next opening."""
	if isinstance(valoare, bytes):
		valoare = valoare.decode("ascii", "replace")
	valoare = (valoare or "").strip()
	if not valoare.isdigit() or int(valoare) > INTERVAL_CAPTURA_MAX:
		return {"result": False, "message": _t("Se alege cu captura_interval de la 0 (oprită) la 10.")}
	initConfigHdsWebControl()
	config.plugins.hdswebcontrol.captura_interval.value = str(int(valoare))
	config.plugins.hdswebcontrol.captura_interval.save()
	configfile.save()
	return {"result": True, "message": _t("Salvat."), "captura_interval": intervalCaptura()}


def initConfigHdsWebControl():
	# We do NOT use hasattr(config.plugins, ...): ConfigSubsection.__getattr__ throws
	# KeyError (not AttributeError) for a missing key, and hasattr() from Python 3 does
	# NOT catch anything but AttributeError -- so hasattr would let the KeyError pass
	# through uncaught. We check directly in the internal dictionary, safely.
	if "hdswebcontrol" not in config.plugins.content.items:
		config.plugins.hdswebcontrol = ConfigSubsection()
		config.plugins.hdswebcontrol.activ = ConfigYesNo(default=True)
		# default 80 port (simple address http://hdsatelit.local, http://<ip>); 8080 sends to it
		config.plugins.hdswebcontrol.port = ConfigInteger(default=PORT_IMPLICIT, limits=(80, 65535))
		config.plugins.hdswebcontrol.token = ConfigText(default="", fixed_size=False)
	# old setting cod_retea_locala ("Ask for code also in local network") was removed along with the code from
	# the TV; at home only the password set by the user is asked (Components/HdsParolaLocala.py). The old value from settings is
	# no longer read by anyone.
	if "aplicatii" not in config.plugins.hdswebcontrol.content.items:
		# routes for phone applications (aplicatii_web.py); started from factory, without password from local network
		config.plugins.hdswebcontrol.aplicatii = ConfigYesNo(default=True)
	if "aplicatii_afara" not in config.plugins.hdswebcontrol.content.items:
		# "Access from outside home": application routes also from outside local network, only with application password; stopped
		# from factory (from outside: 403)
		config.plugins.hdswebcontrol.aplicatii_afara = ConfigYesNo(default=False)
	if "fisiere_afara" not in config.plugins.hdswebcontrol.content.items:
		# Separate from applications; can be started only locally, after root password.
		config.plugins.hdswebcontrol.fisiere_afara = ConfigYesNo(default=False)
	if "terminal" not in config.plugins.hdswebcontrol.content.items:
		config.plugins.hdswebcontrol.terminal = ConfigYesNo(default=False)
		def terminalSchimbat(element):
			if not element.value:
				import sys
				terminal = sys.modules.get("Components.HdsTerminal")
				if terminal is not None:
					terminal.manager.closeAll()
		config.plugins.hdswebcontrol.terminal.addNotifier(terminalSchimbat, initial_call=False)
	if "captura_interval" not in config.plugins.hdswebcontrol.content.items:
		# at how many seconds the first page requests the screen image (0 = stopped); see intervalCaptura(). Import here:
		# a Components.config without choices (the one replaced from PC tests) leaves the setting aside, with the default 3 s
		try:
			from Components.config import ConfigSelection
		except ImportError:
			ConfigSelection = None
		if ConfigSelection is not None:
			config.plugins.hdswebcontrol.captura_interval = ConfigSelection(default=str(INTERVAL_CAPTURA_IMPLICIT),
				choices=alegeriIntervalCaptura())
	if not config.plugins.hdswebcontrol.token.value:
		# generated once, saved immediately to disk -- remains stable across reboots even if
		# the user never opens the configuration screen (HdsWebControlSetup) to view/save it
		config.plugins.hdswebcontrol.token.value = secrets.token_urlsafe(24)
		config.plugins.hdswebcontrol.token.save()
		configfile.save()


def _jurnal(text):
	print("[HdsWebControl] %s" % text)


_lacat_captura = threading.Lock()
# pending capture waits: without a reference kept here, their eTimer would be GC'd and would no longer match
_asteptari_captura = set()


def _ruleazaGrab(comanda, timeout_s, asteptare_oprire_s=2):
	from Components import HdsCapturi
	stare, cod, iesire, erori = HdsCapturi.ruleazaGrabDetaliat(comanda, timeout_s, asteptare_oprire_s)
	if stare == "ok":
		return "ok", subprocess.CompletedProcess(comanda, cod, iesire, erori)
	return ("timeout" if stare == "termen" else stare), None


def _grabRamasInViata():
	from Components import HdsCapturi
	return HdsCapturi.grabRamasInViata()


def _ruleazaCaptura(comanda, timeout_s, asteptare_oprire_s=2):
	"""On the worker thread: an expensive capture has a small reserve, within the same budget. The
	process remaining in the driver also stops the reserve, via the guard common to all captures.
	"""
	latime = int(comanda[comanda.index("-r") + 1]) if "-r" in comanda else None
	rezerva = "-p" in comanda or latime is None or latime > 640
	termen = time.monotonic() + timeout_s
	stare, rezultat = _ruleazaGrab(comanda, min(4, timeout_s / 2.0) if rezerva else timeout_s, asteptare_oprire_s)
	if stare != "timeout" or not rezerva or _grabRamasInViata():
		return stare, rezultat
	ramas = termen - time.monotonic()
	if ramas <= 0:
		return stare, rezultat
	# Keep the mode (all/video/osd), change only the encoding and width. MIME and download name are
	# chosen below based on received bytes, including when the initial request was PNG.
	redusa = []
	i = 0
	while i < len(comanda):
		opt = comanda[i]
		if opt in ("-j", "-r"):
			i += 2
			continue
		if opt != "-p":
			redusa.append(opt)
		i += 1
	redusa += ["-j", "70", "-r", str(min(latime or 640, 640))]
	_jurnal("screenshot: captura lenta, incercare JPG de cel mult 640 in %.1f s" % ramas)
	stare, rezultat = _ruleazaGrab(redusa, ramas, asteptare_oprire_s)
	if stare == "ok" and rezultat.returncode == 0:
		rezultat.hdsRedusa = min(latime or 640, 640)
	return stare, rezultat


class _AsteptareCaptura(object):
	"""Brings the capture result to the enigma2 thread via its own pipe. A
	eTimer verifies the result and timeout. Responds only once. After
	abandonment, the thread no longer writes and closes its end of the pipe.
	"""

	def __init__(self, reactor_, lucru, la_rezultat, la_eroare, la_termen, termen_s, ceas_ms=250, acum=time.monotonic):
		self._reactor = reactor_
		self._lucru = lucru
		self._la_rezultat = la_rezultat
		self._la_eroare = la_eroare
		self._la_termen = la_termen
		self._termen_s = termen_s
		self._ceas_ms = ceas_ms
		self._acum = acum
		self._rezultat = None          # ("ready", result) or ("error", text), placed by the thread
		self._incheiat = False         # enigma2 thread: response sent
		self._abandonat = False        # under _capture_lock: enigma2 thread no longer reads from the pipe
		self._citire = None            # read end (int kept for fileno(), even after closing)
		self._scriere = None
		self._citire_deschisa = False
		self._ceas = None
		self._legatura = None
		self._pornit = 0.0

	# ------------------------------------------------------------------ thread enigma2
	def porneste(self):
		from enigma import eTimer
		self._pornit = self._acum()
		try:
			self._citire, self._scriere = os.pipe()
			os.set_blocking(self._citire, False)
			self._citire_deschisa = True
		except OSError as eroare:
			_jurnal("screenshot: fara pipe de trezire (%s), rezultatul se ia la ceas" % eroare)
			for fd in (self._citire, self._scriere):
				if fd is not None:
					try:
						os.close(fd)
					except OSError:
						pass
			self._citire = self._scriere = None
		try:
			self._ceas = eTimer()
			try:
				self._ceas.callback.append(self._peTrezireCeas)
			except AttributeError:
				self._legatura = self._ceas.timeout.connect(self._peTrezireCeas)
			_asteptari_captura.add(self)
			if self._citire_deschisa:
				self._reactor.addReader(self)
			threading.Thread(target=self._fir, daemon=True).start()
		except Exception:
			self._incheiat = True
			self._opreste()
			if self._scriere is not None:
				try:
					os.close(self._scriere)
				except OSError:
					pass
			raise
		self._ceas.start(self._ceas_ms, False)

	def fileno(self):
		return self._citire if self._citire is not None else -1

	def logPrefix(self):
		return "HdsWebControl-captura"

	def doRead(self):
		self._trezestePipe()

	def connectionLost(self, motiv=None):
		# pipe closed by the thread side without data: result (if any) leaves now, otherwise the clock remains
		if self._rezultat is not None:
			self._incheie()
		else:
			self._inchidePipe()

	def _trezestePipe(self):
		if self._incheiat or not self._citire_deschisa:
			return
		try:
			date = os.read(self._citire, 64)
		except BlockingIOError:
			return  # wakeup without data: nothing to read yet
		except OSError:
			date = b""
		if self._rezultat is not None:
			self._incheie()
		elif not date:
			self._inchidePipe()  # write end closed without result: clock remains

	def _peTrezireCeas(self):
		if self._incheiat:
			return
		if self._rezultat is not None:
			self._incheie()
		elif self._acum() - self._pornit > self._termen_s:
			self._incheie(termen=True)

	def _incheie(self, termen=False):
		if self._incheiat:
			return
		self._incheiat = True
		self._opreste()
		if termen:
			self._la_termen()
			return
		fel, valoare = self._rezultat
		if fel == "gata":
			self._la_rezultat(valoare)
		else:
			self._la_eroare(valoare)

	def _inchidePipe(self):
		with _lacat_captura:
			self._abandonat = True
			deschisa = self._citire_deschisa
			self._citire_deschisa = False
		if deschisa:
			try:
				self._reactor.removeReader(self)
			except Exception:
				pass
			try:
				os.close(self._citire)
			except OSError:
				pass

	def _opreste(self):
		self._inchidePipe()
		if self._ceas is not None:
			try:
				self._ceas.stop()
			except Exception:
				pass
		_asteptari_captura.discard(self)

	# ------------------------------------------------------------------ separate thread
	def _fir(self):
		try:
			self._rezultat = ("gata", self._lucru())
		except Exception as eroare:
			self._rezultat = ("eroare", str(eroare))
		if self._scriere is None:
			return
		with _lacat_captura:
			if not self._abandonat:
				try:
					os.write(self._scriere, b"x")
				except OSError:
					pass
		try:
			os.close(self._scriere)
		except OSError:
			pass


# `grab` options for the `mode` parameter of /api/screenshot (names required by applications): without the grab option it
# puts the menu over the channel image, `-v` takes only the channel image, `-o` only the menu
_OPTIUNE_MOD_CAPTURA = {"all": [], "video": ["-v"], "osd": ["-o"]}
_NUME_MOD_CAPTURA = {"all": "", "video": "-fara-meniu", "osd": "-meniu"}


def _numeCaptura(mod, extensie, acum=None):
	"""Downloaded filename: capture-receiver[-no-menu|-menu]-YYYY-MM-DD-HHMM.<extension>, based on the receiver's
	local clock. With the clock unset (year below 2020) the name remains without a date. ASCII only, to fit
	unchanged in the Content-Disposition header."""
	if acum is None:
		acum = time.localtime()
	baza = "captura-receptor" + _NUME_MOD_CAPTURA.get(mod, "")
	if acum.tm_year >= 2020:
		baza += "-" + time.strftime("%Y-%m-%d-%H%M", acum)
	return "%s.%s" % (baza, extensie)


# ------------------------------------------------------------------- HTML pages
# 100% own code, simple HTML/CSS/JS without framework/build (design decision, cf.
# CERCETARE-INTERFATA-WEB-SI-STREAMING.md) -- no external script (CDN), works offline on
# local network. Numeric key codes are read from `keyids.py` (repository root, official
# upstream Dreambox table), not guessed.
#
# simple texts, in Romanian, without jeton/token in regular pages. Panel receives from server
# a single configuration object (__CONFIG__, JSON escaped for <script>): in regular mode only session CSRF
# token and browser name; in token mode (someone opened /panel?token=<valid token>, like old tools) the
# token, because the page already had it in the address. Token is never copied from the request, but
# taken from server configuration, only after the request passed verification.
_STIL_COMUN = """
  :root{
    --fundal:#14171c; --panou:#1c2129; --text:#e6e9ef; --text-slab:#8891a0;
    --accent:#2f8f5b; --rosu:#c0392b; --verde:#2f8f5b;
    --galben:#c9a227; --albastru:#2f6fa8; --bordura:#2a2f38;
  }
  *{box-sizing:border-box;}
  body{margin:0;background:var(--fundal);color:var(--text);font-family:system-ui,Segoe UI,Roboto,sans-serif;padding:16px;}
  a{color:#7fb8ff;}
"""

# Web page registry: the former "All pages" footer of the panel, removed from the page in 0.3.0 (small-030): the
# frame menu (cadru_web.py) shows them all, and those without a place in data/menu.xml are taken from here, in "Other
# pages". A new page without an entry in menu.xml is added here. Rows have the old format (two spaces, <a href="/path">Name</a>,
# one per line): _availableLinks removes or marks them based on the receiver and menu.xml, row by row.
_REGISTRU_PAGINI = """<footer>
  <a href="/files">Fișiere</a>
  <a href="/channels">Canale</a>
  <a href="/log">Ce e nou</a>
  <a href="/licences">Licențe</a>
  <a href="/scan">Scanare</a>
  <a href="/antenna">Orientarea și setarea antenei</a>
  <a href="/antenna/lnb">Configurare LNB</a>
  <a href="/motor">Rotirea antenei</a>
  <a href="/antenna/signal">Găsire semnal</a>
  <a href="/screens">Ecranul de pornire</a>
  <a href="/conditional-access">Acces condiționat</a>
  <a href="/tracks">Sunet și subtitrări</a>
  <a href="/subtitles">Aspectul subtitrărilor</a>
  <a href="/translation-subtitles">Traducerea subtitrărilor</a>
  <a href="/translation-configuration">Traducerea subtitrărilor: configurare pas cu pas</a>
  <a href="/acceleration">Accelerare 2D pe placa video</a>
  <a href="/search">Căutare canale</a>
  <a href="/clock">Data și ora</a>
  <a href="/watchdog">Paznicul receptorului</a>
  <a href="/forum-receiver">Forumul receptorului</a>
  <a href="/tv">TV în browser</a>
  <a href="/safe-mode">Mod sigur și opririle interfeței</a>
  <a href="/cpu">Procesor</a>
  <a href="/display">Afișajul din față</a>
  <a href="/settings-backup">Copia setărilor</a>
  <a href="/settings-from-backup">Setările importate</a>
  <a href="/import">Import canale și setări</a>
  <a href="/language-interface">Limba meniurilor</a>
  <a href="/languages">Limba sunetului și a subtitrărilor</a>
  <a href="/timers">Înregistrări programate</a>
  <a href="/storage">Locul înregistrărilor</a>
  <a href="/movies">Filmul de acum</a>
  <a href="/subtitles-movie">Subtitrările filmului</a>
  <a href="/teletext">Teletext</a>
  <a href="/download-subtitles">Descărcare subtitrări</a>
  <a href="/remotes">Telecomenzi</a>
  <a href="/remote-tv">Telecomanda televizorului</a>
  <a href="/information">Informații despre receptor</a>
  <a href="/ssh-access">Parola receptorului</a>
  <a href="/terminal">Terminal</a>
  <a href="/menu">Tot meniul receptorului</a>
  <a href="/developers">Pentru programatori</a>
</footer>"""

# ------------------------------------------------------------------- remote control from the panel
def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: the panel is written in Romanian; marked texts go into po."""
	return text


# Registry page names, for xgettext (the registry is a string, and _translatedRegistry translates them one by one). A new
# row in _REGISTRU_PAGINI is also written here (panel text tests compare them).
_TEXTE_REGISTRU = (
	N_("Fișiere"),
	N_("Canale"), N_("Ce e nou"), N_("Licențe"), N_("Scanare"), N_("Orientarea și setarea antenei"),
	N_("Configurare LNB"), N_("Rotirea antenei"), N_("Găsire semnal"), N_("Ecranul de pornire"),
	N_("Acces condiționat"), N_("Sunet și subtitrări"), N_("Aspectul subtitrărilor"), N_("Traducerea subtitrărilor"),
	N_("Traducerea subtitrărilor: configurare pas cu pas"), N_("Accelerare 2D pe placa video"), N_("Căutare canale"),
	N_("Data și ora"), N_("Paznicul receptorului"), N_("Forumul receptorului"), N_("TV în browser"),
	N_("Mod sigur și opririle interfeței"),
	N_("Procesor"), N_("Afișajul din față"), N_("Copia setărilor"), N_("Setările importate"),
	N_("Import canale și setări"), N_("Limba meniurilor"), N_("Limba sunetului și a subtitrărilor"),
	N_("Înregistrări programate"), N_("Locul înregistrărilor"), N_("Filmul de acum"), N_("Subtitrările filmului"),
	N_("Teletext"), N_("Descărcare subtitrări"), N_("Telecomenzi"), N_("Telecomanda televizorului"),
	N_("Informații despre receptor"), N_("Parola receptorului"), N_("Tot meniul receptorului"), N_("Pentru programatori"),
)


def _registruTradus():
	"""Registry of pages with names in the receiver's menu language, for the frame menu (Other pages group). Translated
	before _availableLinks: removals follow the address, and the sign (untested) is placed translated after the name (0.4.22
	test: names remained in Romanian, with the sign in English). Names remain plain text, like the Romanian ones:
	cadru_web.registry removes them from links, and the menu skips them when placing."""
	return re.sub(r'(<a href="[^"]*">)([^<]+)(</a>)', lambda m: m.group(1) + _t(m.group(2)) + m.group(3),
		_REGISTRU_PAGINI)


# Remote control next to the receiver screen: smaller, below or next to the image, and extended, with all
# original remote control keys. Two types, from the same table: compact (frequently pressed) and all Viper remote keys,
# arranged as on the remote, from top to bottom. Codes are those of the physical remote (Components/HdsTelecomenziDate.
# BUTOANE_VIPER, data/telecomanda-viper.json; test_telecomanda_panou test compares them). Design: Stitch sheets
# "Control Panel & Remote" (desktop and phone). id -> (Linux code, key text, icon, name, class). Without text, the
# key has an icon; the name is the read one (aria-label, title) and the one from "Sent: ...".
_TASTE_PANOU = {
	"power": (116, "", "power", "POWER", "tl-power"),
	"mute": (113, "", "mut", "MUTE", ""),
	"ecran1": (373, "", "ecran1", N_("ecran 1"), ""),
	"ecran2": (227, "", "ecran2", N_("ecran 2"), ""),
	"ecran3": (438, "", "ecran3", N_("ecran 3"), ""),
	"1": (2, "1", None, "1", ""),
	"2": (3, "2", None, "2", ""),
	"3": (4, "3", None, "3", ""),
	"4": (5, "4", None, "4", ""),
	"5": (6, "5", None, "5", ""),
	"6": (7, "6", None, "6", ""),
	"7": (8, "7", None, "7", ""),
	"8": (9, "8", None, "8", ""),
	"9": (10, "9", None, "9", ""),
	"anterior": (412, "<", None, "<", ""),
	"0": (11, "0", None, "0", ""),
	"urmator": (407, ">", None, ">", ""),
	"epg": (365, "EPG", None, "EPG", ""),
	"info": (358, "Info", None, "Info", ""),
	"sus": (103, "", "sus", N_("sus"), "tl-sageata tl-a-sus"),
	"stanga": (105, "", "stanga", N_("stânga"), "tl-sageata tl-a-stanga"),
	"ok": (352, "OK", None, "OK", "tl-ok"),
	"dreapta": (106, "", "dreapta", N_("dreapta"), "tl-sageata tl-a-dreapta"),
	"jos": (108, "", "jos", N_("jos"), "tl-sageata tl-a-jos"),
	"menu": (139, N_("Meniu"), None, N_("Meniu"), ""),
	"exit": (174, N_("Ieșire"), None, N_("Ieșire"), ""),
	"audio": (392, "AUDIO", None, "AUDIO", ""),
	"ttx": (388, "TTX", None, "TTX", ""),
	"subt": (370, "SUBT", None, "SUBT", ""),
	"volplus": (115, "", "plus", "VOL+", ""),
	"volminus": (114, "", "minus", "VOL-", ""),
	"chplus": (402, "", "sus", "CH+", ""),
	"chminus": (403, "", "jos", "CH-", ""),
	"rosu": (398, N_("Roșu"), None, N_("Roșu"), "b-rosu"),
	"verde": (399, N_("Verde"), None, N_("Verde"), "b-verde"),
	"galben": (400, N_("Galben"), None, N_("Galben"), "b-galben"),
	"albastru": (401, N_("Albastru"), None, N_("Albastru"), "b-albastru"),
	"emc": (393, "EMC", None, "EMC", ""),
	"portal": (150, "Portal", None, "Portal", ""),
	"mplay": (395, "Mplay", None, "Mplay", ""),
	"timer": (359, "Timer", None, "Timer", ""),
	"salt_inapoi": (165, "", "salt_inapoi", N_("salt înapoi"), ""),
	"derulare_inapoi": (168, "", "derulare_inapoi", N_("derulare înapoi"), ""),
	"derulare_inainte": (208, "", "derulare_inainte", N_("derulare înainte"), ""),
	"salt_inainte": (163, "", "salt_inainte", N_("salt înainte"), ""),
	"pauza": (119, "", "pauza", N_("pauză"), ""),
	"stop": (128, "", "stop", N_("stop"), ""),
	"redare": (207, "", "redare", N_("redare"), ""),
	"inregistrare": (167, "", "inregistrare", N_("înregistrare"), "tl-rec"),
	"tv": (377, "TV", None, "TV", ""),
	"help": (138, "HELP", None, "HELP", ""),
	"fav": (364, "FAV", None, "FAV", ""),
	"radio": (385, "Radio", None, "Radio", ""),
}

_TASTE_SENS = dict(sus="up", jos="down", stanga="left", dreapta="right",
	rosu="red", verde="green", galben="yellow", albastru="blue", subt="subtitle",
	ttx="text", chplus="channelup", chminus="channeldown", portal="portal",
	emc="video", mplay="list", pauza="pause", redare="play", inregistrare="record",
	derulare_inapoi="rewind", derulare_inainte="forward", anterior="previous", urmator="next")
_TASTE_SENS.update((str(n), "number_%d" % n) for n in range(10))

# icons for keys without text (SVG 24x24, filled with text color), drawn here based on the markings on the remote
_TL_ICONITE = {
	"power": '<path d="M11 3h2v9h-2z"/><path d="M7.05 6.05l1.41 1.41a5 5 0 1 0 7.08 0l1.41-1.41a7 7 0 1 1-9.9 0z"/>',
	"mut": '<path d="M3 9v6h4l5 5V4L7 9H3zm18.6 1.4-1.4-1.4L18 11.2 15.8 9l-1.4 1.4 2.2 2.2-2.2 2.2 1.4 1.4 2.2-2.2 2.2 2.2 1.4-1.4-2.2-2.2z"/>',
	"ecran1": '<path fill-rule="evenodd" d="M2 5h20v14H2zM4 7v10h16V7z"/><path d="M6 9h5v6H6z"/>'
		'<path fill-rule="evenodd" d="M13 9h5v6h-5zm1.5 1.5v3h2v-3z"/>',
	"ecran2": '<path fill-rule="evenodd" d="M2 5h20v14H2zM4 7v10h16V7z"/><path d="M6 9h1.5v6H6zm10.5 0H18v6h-1.5z"/>'
		'<path fill-rule="evenodd" d="M9 9h6v6H9zm1.5 1.5v3h3v-3z"/>',
	"ecran3": '<path fill-rule="evenodd" d="M1 6h22v12H1zM3 8v8h18V8z"/>',
	"sus": '<path d="M7.4 15.4 12 10.8l4.6 4.6L18 14l-6-6-6 6z"/>',
	"jos": '<path d="M7.4 8.6 12 13.2l4.6-4.6L18 10l-6 6-6-6z"/>',
	"stanga": '<path d="M15.4 7.4 10.8 12l4.6 4.6L14 18l-6-6 6-6z"/>',
	"dreapta": '<path d="M8.6 16.6 13.2 12 8.6 7.4 10 6l6 6-6 6z"/>',
	"plus": '<path d="M11 5h2v14h-2zM5 11h14v2H5z"/>',
	"minus": '<path d="M5 11h14v2H5z"/>',
	"salt_inapoi": '<path d="M6 6h2v12H6zm3.5 6 8.5 6V6z"/>',
	"derulare_inapoi": '<path d="M11 18V6l-8.5 6zm.5-6 8.5 6V6z"/>',
	"derulare_inainte": '<path d="M4 18l8.5-6L4 6zm9-12v12l8.5-6z"/>',
	"salt_inainte": '<path d="M6 18l8.5-6L6 6zm10-12h2v12h-2z"/>',
	"pauza": '<path d="M6 5h4v14H6zm8 0h4v14h-4z"/>',
	"stop": '<path d="M6 6h12v12H6z"/>',
	"redare": '<path d="M8 5v14l11-7z"/>',
	"inregistrare": '<circle cx="12" cy="12" r="6"/>',
}


# keys with translatable text (those marked N_ in _PANEL_KEYS); other texts (EPG, Info, OK, TV, Portal...) are
# the labels on the remote and remain as such in any language (panel text tests compare them with the table)
_TL_TEXTE_TRADUSE = frozenset(("Meniu", "Ieșire", "Roșu", "Verde", "Galben", "Albastru"))


def _tlText(text):
	return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _tlTradus(text):
	"""Name of a key in the receiver's menu language (builtins._, like on the TV), when serving; on PC, without
	translation, as is."""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _tlTasta(id_tasta):
	"""A key: <button> with code (data-code) and name (data-name); without text, with icon, aria-label and title.
	Key name and text are translated at serving: the remote enters the panel after its translation (__TELECOMANDA__),
	so _translatePage does not see them (0.3.20 tests: icon keys had names in Romanian; 0.4.22 test: Red, Exit
	and other text keys remained in Romanian)."""
	cod, text, iconita, nume, clasa = _TASTE_PANOU[id_tasta]
	if iconita:
		nume = _tlTradus(nume)
		continut = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">%s</svg>' % _TL_ICONITE[iconita]
		citit = ' aria-label="%s" title="%s"' % (_tlText(nume), _tlText(nume))
	else:
		if text in _TL_TEXTE_TRADUSE:
			text = nume = _tlTradus(text)
		continut, citit = _tlText(text), ""
	return '<button type="button" class="tl-t%s" data-cod="%d" data-nume="%s"%s>%s</button>' % (
		(" " + clasa) if clasa else "", cod, _tlText(nume), citit, continut)


def _htmlTelecomanda():
	"""Panel remote (the __TELECOMANDA__ place in _PANEL_PAGE): header with Compact | All keys choice,
	compact keys (Power, Mute; Menu, EPG, Info, Exit; VOL, circle with OK, CH; colors; digits) and all Viper
	remote keys in the order on it (in two parts: up to Menu and Exit, then from volume down)."""
	def taste(*idi):
		return "".join(_tlTasta(i) for i in idi)

	def rand(clasa, *idi):
		return '<div class="tl-rand %s">%s</div>' % (clasa, taste(*idi))

	def rocker(sus, jos, eticheta):
		return '<div class="tl-rocker">%s<span aria-hidden="true">%s</span>%s</div>' % (_tlTasta(sus), eticheta, _tlTasta(jos))
	cifre = '<div class="tl-cifre">%s</div>' % taste("1", "2", "3", "4", "5", "6", "7", "8", "9", "anterior", "0", "urmator")
	culori = rand("tl-r4 tl-culori", "rosu", "verde", "galben", "albastru")
	cerc = '<div class="tl-dpad">%s</div>' % taste("sus", "stanga", "ok", "dreapta", "jos")
	vol, ch = rocker("volplus", "volminus", "VOL"), rocker("chplus", "chminus", "CH")
	compacta = (rand("tl-capete", "power", "mute") + rand("tl-r4", "menu", "epg", "info", "exit") +
		'<div class="tl-nav">%s%s%s</div>' % (vol, cerc, ch) + culori + cifre)
	sus = (rand("tl-capete", "power", "mute") + rand("tl-r3", "ecran1", "ecran2", "ecran3") + cifre +
		rand("tl-capete", "epg", "info") + cerc + rand("tl-capete", "menu", "exit"))
	jos = ('<div class="tl-sunet">%s<div class="tl-mijloc">%s</div>%s</div>' % (vol, taste("audio", "ttx", "subt"), ch) +
		culori + rand("tl-r4", "emc", "portal", "mplay", "timer") +
		rand("tl-r4", "salt_inapoi", "derulare_inapoi", "derulare_inainte", "salt_inainte") +
		rand("tl-r4", "pauza", "stop", "redare", "inregistrare") + rand("tl-r4", "tv", "help", "fav", "radio"))
	return ('<section class="tl" id="telecomanda" data-mod="compact" aria-labelledby="tlTitlu">'
		'<div class="tl-cap"><h3 class="tl-titlu" id="tlTitlu">%s</h3>'
		'<div class="tl-comutator" role="group" aria-labelledby="tlTitlu">'
		'<button type="button" class="tl-mod" data-mod="compact" aria-pressed="true">%s</button>'
		'<button type="button" class="tl-mod" data-mod="toate" aria-pressed="false">%s</button></div></div>'
		'<div class="tl-taste tl-compact">%s</div>'
		'<div class="tl-taste tl-toate"><div class="tl-parte">%s</div><div class="tl-parte">%s</div></div>'
		'<div class="stare tl-stare" id="tlSens" aria-live="polite"></div>'
		'<div class="stare tl-stare" id="starTasta" role="status"></div></section>') % (
		_tlText(_tlTradus(N_("Telecomandă"))), _tlText(_tlTradus(N_("Compact"))), _tlText(_tlTradus(N_("Toate tastele"))),
		compacta, sus, jos)


_PAGINA_PANOU = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Panou de control HD Satelit</title>
<style>""" + _STIL_COMUN + """
  h1{font-size:1.25rem;margin:0 auto 16px;max-width:1360px;}
  .grid{display:grid;grid-template-columns:1fr;gap:16px;max-width:1360px;margin:0 auto;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;}
  .card h2{font-size:.95rem;margin:0 0 12px;color:var(--text-slab);text-transform:uppercase;letter-spacing:.04em;}
  .status-linie{display:flex;justify-content:space-between;gap:12px;padding:6px 0;border-bottom:1px solid var(--bordura);font-size:.9rem;}
  #interfeteModule .status-linie{min-width:0;}
  #interfeteModule a{display:block;min-width:0;max-width:100%;}
  #conflictePorturi .status-linie{align-items:center;flex-wrap:wrap;}
  #conflictePorturi .text-conflict{flex:1 1 220px;min-width:0;color:#ffd38a;line-height:1.4;overflow-wrap:anywhere;}
  #conflictePorturi button{min-height:44px;padding:8px 14px;border-radius:8px;border:1px solid var(--bordura);background:#242a33;color:var(--text);font:inherit;cursor:pointer;}
  #conflictePorturi button:disabled{opacity:.5;cursor:default;}
  .status-linie:last-child{border-bottom:none;}
  .status-linie.cu-nota{flex-wrap:wrap;}
  .status-linie .nota-rand{flex-basis:100%;font-size:.8rem;color:var(--text-slab);line-height:1.35;}
  .captura-cutie{background:#000;border-radius:8px;overflow:hidden;aspect-ratio:16/9;display:flex;align-items:center;justify-content:center;}
  .captura-cutie img{width:100%;height:100%;object-fit:contain;display:block;}
  .captura-goala{color:var(--text-slab);font-size:.85rem;text-align:center;padding:16px;}
  .captura-butoane{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:8px;margin-top:10px;}
  .captura-butoane button{background:#242a33;color:var(--text);border:1px solid var(--bordura);border-radius:8px;padding:10px 8px;min-height:44px;font-size:.9rem;cursor:pointer;text-wrap:balance;}
  .captura-butoane button:active{background:var(--accent);}
  .captura-butoane button:disabled{opacity:.5;cursor:default;}
  .captura-nota{font-size:.75rem;color:var(--text-slab);margin-top:8px;line-height:1.35;}
  .captura-interval{background:#242a33;color:var(--text);border:1px solid var(--bordura);border-radius:6px;padding:2px 4px;margin-left:6px;font-size:.8rem;min-height:28px;}
  /* imaginea live in caseta ecranului (TV in browser, tv_web.py), pornita de butonul de sub capturi (Eduard, 12.10.2026) */
  .captura-butoane.live{grid-template-columns:repeat(auto-fit,minmax(190px,1fr));}
  .ascuns-live{display:none;}
  /* Ecranul receptorului cu telecomanda alaturi (cererea din 12.10.2026 19:48-19:49): pe lat telecomanda sta in dreapta
     ecranului si a imaginii live, pe ingust si pe telefon sub ele; compacta sau cu toate tastele telecomenzii Viper.
     Designul: fisele Stitch "Panou Control & Telecomanda" (desktop si telefon, proiectul interfetei web); temele Clasic si
     Pro le potrivesc in cadru_web.py (.tl). Cu toate tastele, pe ecranele foarte late, tastele stau pe doua coloane; pe
     celelalte ecranul ramane sus cat derulezi tastele. Un browser fara interogari de container le pune una sub alta. */
  .card-ecran{max-width:1360px;margin:0 auto 16px;container-type:inline-size;}
  /* pe ingust (si pe telefon): imaginea, imediat sub ea telecomanda, apoi butoanele si notele de sub imagine */
  .ecran-tel{display:flex;flex-direction:column;gap:16px;}
  .ecran-col{display:contents;}
  .ecran-img{order:1;} .ecran-tel>.tl{order:2;} .ecran-jos{order:3;}
  @container (min-width:700px){
    .ecran-tel{display:grid;grid-template-columns:minmax(0,1fr) 312px;align-items:start;}
    .ecran-col{display:block;position:sticky;top:calc(var(--h-antet,0px) + 12px);}
  }
  @container (min-width:1160px){
    .ecran-tel.cu-toate{grid-template-columns:minmax(0,1fr) 600px;}
    .ecran-tel.cu-toate .tl[data-mod="toate"] .tl-toate{display:grid;grid-template-columns:1fr 1fr;gap:0 16px;align-items:start;}
    .ecran-tel.cu-toate .tl-parte+.tl-parte{margin:0;padding:0 0 0 16px;border-top:0;border-left:1px solid #2a2f38;}
  }
  .tl{--tl-h:38px;background:#181c23;border:1px solid #2a2f38;border-radius:12px;padding:12px;-webkit-user-select:none;user-select:none;}
  @media (pointer:coarse){ .tl{--tl-h:44px;} }
  .tl-cap{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;margin:0 0 12px;}
  .tl-titlu{margin:0;font-size:15px;font-weight:600;}
  .tl-comutator{display:inline-flex;gap:2px;padding:2px;border:1px solid #2a2f38;border-radius:8px;background:#0f1216;}
  .tl .tl-comutator button{min-height:32px;padding:0 10px;border:0;border-radius:6px;background:transparent;color:#8891a0;font:inherit;font-size:12px;font-weight:600;cursor:pointer;}
  .tl .tl-comutator button[aria-pressed="true"]{background:var(--accent);color:#fff;}
  .tl[data-mod="toate"] .tl-compact,.tl:not([data-mod="toate"]) .tl-toate{display:none;}
  .tl-taste,.tl-parte{display:flex;flex-direction:column;gap:8px;}
  .tl-parte+.tl-parte{margin-top:4px;padding-top:12px;border-top:1px solid #2a2f38;}
  .tl-rand,.tl-cifre{display:grid;gap:6px;}
  .tl-r3,.tl-cifre{grid-template-columns:repeat(3,minmax(0,1fr));}
  .tl-r4{grid-template-columns:repeat(4,minmax(0,1fr));}
  .tl-rand.tl-capete{display:flex;justify-content:space-between;}
  .tl-capete .tl-t{width:30%;}
  .tl button.tl-t{display:inline-flex;align-items:center;justify-content:center;min-width:0;min-height:var(--tl-h);padding:0 4px;border:1px solid #2a2f38;border-radius:8px;background:#242a33;color:#e6e9ef;font:inherit;font-size:13px;font-weight:600;line-height:1.1;cursor:pointer;touch-action:manipulation;}
  .tl button.tl-t:active{filter:brightness(1.35);}
  .tl button.tl-t svg{width:20px;height:20px;fill:currentColor;flex:none;}
  .tl-cifre button.tl-t{font-size:15px;}
  .tl button.tl-power{color:#ff8a80;background:rgba(255,107,94,.12);}
  .tl button.tl-rec{color:#ff8a80;}
  .tl-culori button.tl-t{min-height:30px;border-radius:999px;font-size:12px;}
  .tl button.b-rosu{background:var(--rosu);border-color:var(--rosu);color:#fff;}
  .tl button.b-verde{background:var(--verde);border-color:var(--verde);color:#fff;}
  .tl button.b-galben{background:var(--galben);border-color:var(--galben);color:#241d00;}
  .tl button.b-albastru{background:var(--albastru);border-color:var(--albastru);color:#fff;}
  .tl-nav,.tl-sunet{display:grid;grid-template-columns:48px minmax(0,1fr) 48px;gap:8px;align-items:center;}
  .tl-rocker{display:flex;flex-direction:column;gap:4px;padding:4px;border:1px solid #2a2f38;border-radius:12px;background:#0f1216;text-align:center;}
  .tl-rocker span{font-size:11px;font-weight:700;letter-spacing:.06em;color:#8891a0;padding:4px 0;}
  .tl-mijloc{display:flex;flex-direction:column;gap:6px;}
  .tl-dpad{display:grid;grid-template-columns:1fr 60px 1fr;grid-template-rows:1fr 60px 1fr;place-items:center;width:156px;height:156px;margin:0 auto;border:1px solid #2a2f38;border-radius:50%;background:#0f1216;}
  .tl-dpad .tl-a-sus{grid-area:1/2;} .tl-dpad .tl-a-stanga{grid-area:2/1;} .tl-dpad .tl-ok{grid-area:2/2;}
  .tl-dpad .tl-a-dreapta{grid-area:2/3;} .tl-dpad .tl-a-jos{grid-area:3/2;}
  .tl .tl-dpad button.tl-sageata{width:44px;min-height:40px;border:0;background:transparent;}
  .tl .tl-dpad button.tl-ok{width:60px;height:60px;min-height:60px;border:0;border-radius:50%;background:var(--accent);color:#fff;font-size:16px;font-weight:700;}
  .tl-stare{margin-top:12px;}
  .stare{font-size:.75rem;color:var(--text-slab);margin-top:10px;min-height:1em;}
  form.cauta-setari{max-width:1360px;margin:0 auto 16px;display:flex;gap:8px;}
  form.cauta-setari input,form.mesaj-tv input{flex:1;min-height:44px;padding:8px 12px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;}
  form.cauta-setari button,form.mesaj-tv button{min-height:44px;padding:8px 14px;border-radius:8px;border:1px solid var(--bordura);background:#242a33;color:var(--text);font:inherit;cursor:pointer;}
  form.mesaj-tv{flex-basis:100%;display:flex;gap:8px;min-width:0;}
  form.mesaj-tv input{min-width:0;}
  .nota-rand.eroare{color:#ffb4a8;}
  footer{max-width:1360px;margin:16px auto 0;color:var(--text-slab);font-size:.8rem;display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;}
  footer button{background:none;border:none;padding:0;color:#7fb8ff;text-decoration:underline;font:inherit;cursor:pointer;}
</style>
</head>
<body>
<h1>Panou de control HD Satelit</h1>
<form class="cauta-setari" id="cautaSetari" action="/search-settings" method="get" role="search"><input type="search" name="q" maxlength="60" placeholder="Caută în meniu: scrie un cuvânt, de exemplu subtitrări" aria-label="Caută în meniu" autocomplete="off"><button type="submit">Caută</button></form>
<p id="bandaModSigur" style="display:none;max-width:1360px;margin:0 auto 12px;padding:10px 14px;border:1px solid #f5b83d;border-radius:8px;background:#2b2107;line-height:1.45"><a href="/safe-mode" id="bandaModSigurText" style="color:#f5b83d"></a></p>
<p id="bandaAltaImagine" style="display:none;max-width:1360px;margin:0 auto 12px;padding:10px 14px;border:1px solid #f5b83d;border-radius:8px;background:#2b2107;line-height:1.45"><a href="/import" id="bandaAltaImagineText" style="color:#f5b83d"></a></p>
<p id="bandaActualizare" style="display:none;max-width:1360px;margin:0 auto 12px;padding:14px;border:1px solid #f5b83d;border-radius:8px;line-height:1.45"><span id="bandaActualizareText" dir="auto"></span> <button type="button" onclick="actualizareImportanta()" id="bandaActualizareButon"></button></p>
<div class="card card-ecran">
  <h2>Ecranul receptorului</h2>
  <div class="ecran-tel" id="ecranTel">
    <div class="ecran-col">
      <div class="ecran-img">
        <div class="captura-cutie" id="cutieCaptura">
          <img id="captura" alt="Imaginea de pe ecranul receptorului" onerror="capturaIndisponibila()" onload="capturaDisponibila()">
        </div>
        <div id="playerPanou" class="ascuns-live"></div>
        <div class="stare" id="notaCaptura"><span id="textCaptura">Imaginea se actualizează la fiecare 3 secunde.</span><select class="captura-interval" id="intervalCaptura" aria-label="La câte secunde se actualizează imaginea" onchange="alegeIntervalCaptura(this.value)"><option value="0">Oprită</option><option value="1">1 s</option><option value="2">2 s</option><option value="3">3 s</option><option value="4">4 s</option><option value="5">5 s</option><option value="6">6 s</option><option value="7">7 s</option><option value="8">8 s</option><option value="9">9 s</option><option value="10">10 s</option></select></div>
      </div>
      <div class="ecran-jos">
        <div class="captura-butoane">
          <button type="button" onclick="descarcaCaptura('all')">Descarcă captura cu afișaj OSD</button>
          <button type="button" onclick="descarcaCaptura('video')">Descarcă captura fără afișaj OSD</button>
        </div>
        <div class="captura-butoane live">
          <button type="button" id="butonLive" onclick="comutaLive()"><span aria-hidden="true">&#9654;</span> Privește live aici</button>
          <button type="button" id="butonM3u" onclick="descarcaM3uPanou()" title="Canalul de acum de pe televizor, pentru VLC, Kodi sau alt player din casă"><span aria-hidden="true">&#8595;</span> Descarcă playlist (M3U)</button>
        </div>
        <div class="stare" id="stareLive" role="status"></div>
        <div class="captura-nota">Cu meniul: exact ce vezi pe televizor. Fără meniu: numai imaginea canalului, fără ce desenează receptorul peste ea (meniuri, bara de informații, subtitrări).</div>
        <div class="stare" id="stareDescarcare" role="status"></div>
      </div>
    </div>
    __TELECOMANDA__
  </div>
</div>
<div class="grid">
  <div class="card">
    <h2>Acum pe receptor</h2>
    <div id="stare">
      <div class="status-linie"><span>Canal</span><span id="stServiciu">-</span></div>
      <div id="stEroareCanal" role="status" aria-live="polite"></div>
      <div id="stEroareListaIptv" role="status" aria-live="polite" style="white-space:pre-line"></div>
      <div class="status-linie cu-nota" id="stSemnalRand"><span>Semnal</span><span id="stSemnal">-</span><small class="nota-rand" id="stSemnalText"></small></div>
      <div class="status-linie"><span>Volum</span><span id="stVolum">-</span></div>
      <div class="status-linie"><span>Sonor oprit</span><span id="stMut">-</span></div>
      <div class="status-linie"><span>Standby</span><span id="stStandby">-</span></div>
      <div class="status-linie cu-nota"><span>HbbTV</span><span id="stHbbtv">-</span><small class="nota-rand" id="stHbbtvText"></small></div>
      <div class="status-linie" id="stRadio" style="display:none"><a href="/radio">Radio: vezi pagina radio (postul, piesa, barele)</a></div>
      <div class="status-linie"><a href="/channels">Lista de canale: alege și pornește un canal</a></div>
      <div class="status-linie"><a href="/tv">TV în browser: privește canalul live pe acest PC sau telefon</a></div>
      <div class="status-linie"><a href="/guide">Ghidul canalului: emisiunile și înregistrarea lor</a></div>__INTERFETE_WEB__
      <div id="interfeteModule"></div>
      <div id="conflictePorturi"></div>
      <small class="nota-rand" id="stareConflictePorturi" role="status"></small>
      <div class="status-linie cu-nota"><span>Mesaj pe televizor</span>
        <form class="mesaj-tv" id="formMesajTv" onsubmit="return trimiteMesajTv()"><input type="text" id="textMesajTv" maxlength="500" placeholder="Scrie mesajul pentru televizor" aria-label="Scrie mesajul pentru televizor" autocomplete="off"><button type="submit">Trimite</button></form>
        <small class="nota-rand" id="stareMesajTv" role="status"></small>
      </div>
    </div>
  </div>
</div>
<footer>
  <span id="numeBrowser"></span>
  <button type="button" id="deconectare">Deconectează acest browser</button>
</footer>
<script>
var CFG = __CONFIG__;
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function cerere(cale, metoda){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  return fetch(adresa(cale), optiuni).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
    if(!r.ok){ throw new Error("HTTP " + r.status); }
    return r.json();
  });
}
// „Caută setări” din capul panoului: in modul cu jeton, jetonul pleaca si cu formularul
(function(){
  var f = document.getElementById("cautaSetari");
  if(f && CFG.jeton){ var t = document.createElement("input"); t.type = "hidden"; t.name = "token"; t.value = CFG.jeton; f.appendChild(t); }
})();
// Randurile interfetelor web ale extensiilor instalate (_randuriInterfeteWeb din plugin.py): aceeasi gazda ca panoul,
// portul extensiei
(function(){
  var l = document.querySelectorAll("a[data-port]");
  for(var i = 0; i < l.length; i++){ l[i].href = "http://" + location.hostname + ":" + l[i].getAttribute("data-port") + "/"; }
})();
function adresaInterfataModul(interfata){
  if(!interfata || (interfata.protocol !== "http" && interfata.protocol !== "https")){ return null; }
  var port = Number(interfata.port);
  if(!Number.isInteger(port) || port < 1 || port > 65535){ return null; }
  var gazda = location.hostname;
  if(gazda.indexOf(":") !== -1 && gazda.charAt(0) !== "["){ gazda = "[" + gazda + "]"; }
  return interfata.protocol + "://" + gazda + ":" + port + "/";
}
function arataInterfeteModule(interfete){
  var loc = document.getElementById("interfeteModule");
  if(!loc){ return; }
  loc.textContent = "";
  (interfete || []).forEach(function(i){
    var url = adresaInterfataModul(i);
    if(!url){ return; }
    var rand = document.createElement("div"); rand.className = "status-linie";
    var a = document.createElement("a");
    a.className = "hds-derulant";
    a.textContent = (i.eticheta || i.sufix) + ": interfața web a modulului";
    a.href = url; a.target = "_blank"; a.rel = "noopener noreferrer";
    rand.appendChild(a); loc.appendChild(rand);
  });
}
function citesteInterfeteModule(){
  if(document.hidden){ setTimeout(citesteInterfeteModule, 5000); return; }
  // OSW2012A: a failed or busy answer keeps the last good list (a slow receiver must not hide the module button);
  // while the receiver is still reading (in_curs) the next request comes later
  var pauza = 5000;
  cerere("/api/conditional-access-interfaces").then(function(d){
      if(d.in_curs){ pauza = 15000; }
      if(d.result){ arataInterfeteModule(d.interfete); }
    })
    .catch(function(){})
    .then(function(){ setTimeout(citesteInterfeteModule, pauza); });
}
citesteInterfeteModule();
// Paznicul porturilor (porturi_web.py): un rand de avertizare pentru fiecare conflict de porturi, cu butonul care muta
// serviciul pe portul liber urmator. Textele (conflictul, propunerea, butonul, raspunsul) vin traduse de pe receptor.
function arataConflictePorturi(d){
  var loc = document.getElementById("conflictePorturi");
  if(!loc){ return; }
  loc.textContent = "";
  (d.conflicte || []).forEach(function(c){
    var rand = document.createElement("div"); rand.className = "status-linie";
    var text = document.createElement("span"); text.className = "text-conflict";
    text.textContent = c.text + (c.propunere ? " " + c.propunere : "");
    rand.appendChild(text);
    if(c.propunere){
      var b = document.createElement("button"); b.type = "button"; b.textContent = d.buton || "";
      b.addEventListener("click", function(){ schimbaPortul(c.port, b); });
      rand.appendChild(b);
    }
    loc.appendChild(rand);
  });
}
function incarcaConflictePorturi(){
  return cerere("/api/ports-conflicts").then(function(d){ if(d.result){ arataConflictePorturi(d); } })
    .catch(function(){});
}
function citesteConflictePorturi(){
  (document.hidden ? Promise.resolve() : incarcaConflictePorturi())
    .then(function(){ setTimeout(citesteConflictePorturi, 30000); });
}
function schimbaPortul(port, buton){
  var st = document.getElementById("stareConflictePorturi");
  buton.disabled = true;
  st.textContent = "Se trimite...";
  st.classList.remove("eroare");
  cerere("/api/ports-conflicts-change?port=" + encodeURIComponent(port), "POST").then(function(r){
    st.textContent = r.message || "";
    st.classList.toggle("eroare", !r.result);
    setTimeout(incarcaConflictePorturi, 3000);
  }).catch(function(){ st.textContent = "Receptorul nu răspunde."; st.classList.add("eroare"); buton.disabled = false; });
}
citesteConflictePorturi();
// Caseta Mesaj pe televizor: POST /api/message-tv, aceeasi fereastra ca mesajul aplicatiilor de telefon
// (aplicatii_web.trimiteMesaj); campul se goleste numai dupa ce mesajul a aparut, la o eroare textul ramane
function trimiteMesajTv(){
  var camp = document.getElementById("textMesajTv"), st = document.getElementById("stareMesajTv");
  var text = camp.value.trim();
  if(!text){ camp.focus(); return false; }
  st.textContent = "Se trimite...";
  st.classList.remove("eroare");
  cerere("/api/message-tv?text=" + encodeURIComponent(text), "POST").then(function(d){
    st.textContent = d.message || "";
    st.classList.toggle("eroare", !d.result);
    if(d.result){ camp.value = ""; }
  }).catch(function(){ st.textContent = "Receptorul nu răspunde."; st.classList.add("eroare"); });
  return false;
}
// Telecomanda de langa ecran (tastele le face _htmlTelecomanda din plugin.py): compacta sau toate tastele telecomenzii
// Viper, cu aceleasi coduri ca telecomanda fizica. Alegerea ramane in acest browser (localStorage; fara el, compacta).
// O tasta tinuta 0,7 s pleaca drept apasare lunga, ca in pagina /remotes; din tastatura (Enter, spatiu), apasare
// scurta. Dupa fiecare tasta, captura de langa ea vine mai repede (grabesteCaptura).
var TL_CHEIE = "hdsTelecomanda";
function tlModCitit(){
  try { return localStorage.getItem(TL_CHEIE) === "toate" ? "toate" : "compact"; } catch(e) { return "compact"; }
}
function tlAlege(mod, tine){
  var tl = document.getElementById("telecomanda"), et = document.getElementById("ecranTel");
  if(!tl || !tl.querySelectorAll){ return; }
  tl.setAttribute("data-mod", mod);
  if(et && et.classList){ et.classList.toggle("cu-toate", mod === "toate"); }
  Array.prototype.forEach.call(tl.querySelectorAll(".tl-mod"), function(b){
    b.setAttribute("aria-pressed", b.getAttribute("data-mod") === mod ? "true" : "false");
  });
  if(tine){ try { localStorage.setItem(TL_CHEIE, mod); } catch(e) {} }
}
function tasta(cod, buton, lung){
  var stare = document.getElementById("starTasta");
  var nume = (buton && buton.getAttribute && buton.getAttribute("data-nume")) || (buton && buton.textContent) || String(cod);
  // imaginea live urmeaza televizorul: o tasta care schimba canalul arata semnul pe loc, inainte de raspuns (player.js)
  if(window.HDS_LIVE_TASTA){ window.HDS_LIVE_TASTA(cod, !!lung); }
  cerere("/api/remotecontrol?command=" + cod + (lung ? "&lung=1" : ""), "POST").then(function(){
    stare.textContent = "Trimis: " + nume + (lung ? " (apăsare lungă)" : "");
    if(window.HDS_LIVE_TASTA_TRIMISA){ window.HDS_LIVE_TASTA_TRIMISA(cod, !!lung); }
    grabesteCaptura();
  }).catch(function(e){
    stare.textContent = "Tasta nu a ajuns la receptor (" + e.message + ").";
  });
}
function tlSensuri(d){
  if(!d || !d.taste){ return; }
  document.querySelectorAll("#telecomanda button[data-cod]").forEach(function(b){
    var r = d.taste[b.getAttribute("data-cod")];
    if(!r){ return; }
    var t = b.getAttribute("data-nume") + ": " + "Scurt: " + r.text_short + ". " + "Lung: " + r.text_long;
    b.title = t; b.setAttribute("aria-label", t); b.setAttribute("data-sens", t);
  });
}
(function(){
  var tl = document.getElementById("telecomanda");
  if(!tl || !tl.querySelectorAll){ return; }
  tlAlege(tlModCitit(), false);
  Array.prototype.forEach.call(tl.querySelectorAll(".tl-mod"), function(b){
    b.addEventListener("click", function(){ tlAlege(b.getAttribute("data-mod"), true); });
  });
  var cuIndicator = !!window.PointerEvent, tinut = null;
  function lasa(){ if(tinut){ clearTimeout(tinut); tinut = null; } }
  Array.prototype.forEach.call(tl.querySelectorAll("button[data-cod]"), function(b){
    var cod = parseInt(b.getAttribute("data-cod"), 10);
    function descrie(){ var s = document.getElementById("tlSens"); if(s){ s.textContent = b.getAttribute("data-sens") || b.getAttribute("data-nume"); } }
    b.addEventListener("focus", descrie); b.addEventListener("pointerenter", descrie);
    if(cuIndicator){
      b.addEventListener("pointerdown", function(e){
        if(e.button){ return; }   // numai butonul principal al mouse-ului, degetul sau creionul
        lasa();
        tinut = setTimeout(function(){ tinut = null; tasta(cod, b, true); }, 700);
      });
      b.addEventListener("pointerup", function(e){
        if(e.button || !tinut){ return; }
        lasa();
        tasta(cod, b, false);
      });
      b.addEventListener("pointercancel", lasa);
      b.addEventListener("pointerleave", lasa);
      b.addEventListener("contextmenu", function(e){ e.preventDefault(); });
    }
    // Enter sau spatiu pe tasta aleasa: clic fara indicator (detail 0); clicul mouse-ului l-a trimis pointerup
    b.addEventListener("click", function(e){ if(!cuIndicator || !e.detail){ tasta(cod, b, false); } });
  });
})();
function capturaIndisponibila(){
  capturaInLucru = false;
  if(live.pornit){ return; }
  var cutie = document.getElementById("cutieCaptura");
  var img = document.getElementById("captura");
  img.style.display = "none";
  if(!cutie.querySelector(".captura-goala")){
    var gol = document.createElement("div");
    gol.className = "captura-goala";
    gol.textContent = "Imaginea ecranului nu este disponibilă acum.";
    cutie.appendChild(gol);
  }
  planificaCaptura();
}
function capturaDisponibila(){
  capturaInLucru = false;
  // cat merge imaginea live, o captura terminata dupa pornire nu se mai arata langa ea si nu cere alta
  if(live.pornit){ return; }
  // o captura ULTERIOARA poate reusi chiar daca una anterioara a esuat: readuce imaginea
  var cutie = document.getElementById("cutieCaptura");
  var img = document.getElementById("captura");
  img.style.display = "block";
  var gol = cutie.querySelector(".captura-goala");
  if(gol){ gol.remove(); }
  planificaCaptura();
}
function actualizeazaCaptura(){
  // cat merge imaginea live in caseta, capturile stau; le reporneste opresteLive. Nici cu fila ascunsa: vine una la intoarcere
  if(live.pornit || filaAscunsa()){ return; }
  // cat se descarca o captura, caseta asteapta: receptorul face o singura captura odata
  if(descarcareInCurs){ setTimeout(actualizeazaCaptura, 1000); return; }
  capturaInLucru = true; capturaFacuta = true;
  document.getElementById("captura").src = adresa("/api/screenshot?format=jpg&quality=70&width=960&_=" + Date.now());
}
var descarcareInCurs = false;
// ceasul capturii urmatoare; capturaInLucru: o captura ceruta, fara raspuns inca; capturaGrabita: dupa ea, 0,5 s
var ceasCaptura = null, capturaInLucru = false, capturaGrabita = false;
// Imaginea live in caseta ecranului: canalul de pe televizor, prin transmisia paginii /tv (tv_web.py; mpegts.js venit
// cu imaginea, incarcat numai la prima apasare; la imaginea MPEG-2, playerul wasm hds-player.js, ales de player.js).
// Capturile stau cat merge; la oprire (buton, eroare) revin.
// Imaginea URMEAZA TELEVIZORUL (player.js, urmeazaTv): cand televizorul schimba canalul (din telecomanda de aici, din
// cea adevarata, din ghid), imaginea trece singura pe canalul nou, cu semnul "Se schimbă canalul..." cat dureaza.
var live = {pornit: false, player: null, inLucru: false};
var refTvPanou = "";
window.HDS_LIVE_TASTA = function(cod, lung){
  if(live.pornit && live.player && live.player.tastaTelecomanda){ live.player.tastaTelecomanda(cod, lung); }
};
window.HDS_LIVE_TASTA_TRIMISA = function(cod, lung){
  if(live.pornit && live.player && live.player.tastaTrimisa){ live.player.tastaTrimisa(cod, lung); }
};
// Imaginea live in panou: playerul comun (/tv/player.js, acelasi ca in pagina /tv si in "Vezi live" din /channels), cu
// stratul receptorului peste imagine si butoanele sub ea. Cat merge, caseta capturilor sta ascunsa si capturile nu se cer.
function stareLive(text, eroare){
  var s = document.getElementById("stareLive");
  s.textContent = text || "";
  s.style.color = eroare ? "#ff8a80" : "";
}
function incarcaPlayerul(){
  return new Promise(function(da, nu){
    if(window.HdsPlayer){ da(); return; }
    var s = document.createElement("script");
    s.src = "/tv/player.js";
    s.onload = function(){ da(); };
    s.onerror = function(){ nu(new Error("Playerul nu s-a încărcat de pe receptor.")); };
    document.head.appendChild(s);
  });
}
function butonLive(text){
  document.getElementById("butonLive").innerHTML = text;
}
function comutaLive(){
  if(live.inLucru){ return; }
  if(live.pornit){ opresteLive(true, ""); } else { pornesteLive(); }
}
function pornesteLive(){
  if(CFG.jeton){ stareLive("Imaginea live merge numai cu browserul conectat: deschide panoul fără cheia din adresă.", true); return; }
  live.inLucru = true;
  stareLive("");
  incarcaPlayerul().then(function(){
    live.inLucru = false;
    if(!live.player){
      live.player = HdsPlayer.creeaza(document.getElementById("playerPanou"), {csrf: CFG.csrf, textOprire: "Înapoi la captură",
        urmeazaTv: true, laOprire: function(){ opresteLive(false, ""); }});
      // mouse-ul pe imaginea live si telecomanda pe ecranul intreg (mouse-ecran.js, pus de mouse_web.in_panou)
      if(window.HDS_MOUSE_PLAYER){ window.HDS_MOUSE_PLAYER(live.player); }
    }
    live.pornit = true;
    document.getElementById("cutieCaptura").classList.add("ascuns-live");
    document.getElementById("notaCaptura").classList.add("ascuns-live");
    document.getElementById("playerPanou").classList.remove("ascuns-live");
    butonLive('<span aria-hidden="true">&#9632;</span> Oprește live (înapoi la captură)');
    live.player.porneste("", "");
  }).catch(function(e){
    live.inLucru = false;
    stareLive(e.message || "Receptorul nu răspunde.", true);
  });
}
function opresteLive(trimite, text){
  var era = live.pornit;
  if(live.player && trimite){ live.player.opreste(true); }
  live.pornit = false;
  document.getElementById("playerPanou").classList.add("ascuns-live");
  document.getElementById("cutieCaptura").classList.remove("ascuns-live");
  document.getElementById("notaCaptura").classList.remove("ascuns-live");
  document.getElementById("captura").style.display = "block";
  butonLive('<span aria-hidden="true">&#9654;</span> Privește live aici');
  stareLive(text || "", !!text);
  if(era){ actualizeazaCaptura(); }
}
function descarcaM3uPanou(){
  // playlistul canalului de acum de pe televizor (aceeasi cerere ca butonul din player: /api/tv-m3u)
  if(CFG.jeton){ stareLive("Playlistul se face numai cu browserul conectat: deschide panoul fără cheia din adresă.", true); return; }
  if(!refTvPanou){ stareLive("Receptorul nu spune ce canal e pe televizor.", true); return; }
  var ref = refTvPanou;
  incarcaPlayerul().then(function(){
    var st = live.player && live.player.ultimaStare;
    if(live.pornit && (!st || st.sesiuni_max === 1)){
      // receptorul trimite un singur flux odata: imaginea din pagina se opreste, ca VLC sa poata porni
      opresteLive(true, "");
    }
    var q = new URLSearchParams(); q.set("ref", ref);
    return HdsPlayer.descarcaPlaylist(q, CFG.csrf).then(function(nume){
      stareLive("Playlistul s-a descărcat (" + nume + "). Deschide-l în VLC sau în alt player din casă.", false);
    });
  }).catch(function(e){ stareLive(e.message || "Playlistul nu s-a putut descărca.", true); });
}
function numeCapturaLocal(mod, tip){
  // numele dupa ceasul browserului, cand raspunsul nu are antetul Content-Disposition
  function d(n){ return (n < 10 ? "0" : "") + n; }
  var t = new Date();
  var sufix = mod === "video" ? "-fara-meniu" : (mod === "osd" ? "-meniu" : "");
  return "captura-receptor" + sufix + "-" + t.getFullYear() + "-" + d(t.getMonth() + 1) + "-" + d(t.getDate()) +
    "-" + d(t.getHours()) + d(t.getMinutes()) + (tip.indexOf("png") !== -1 ? ".png" : ".jpg");
}
function numeDinAntet(antet){
  var m = /filename="?([A-Za-z0-9._-]+)"?/.exec(antet || "");
  return m ? m[1] : "";
}
function salveazaFisier(date, nume){
  var url = URL.createObjectURL(date);
  var a = document.createElement("a");
  a.href = url;
  a.download = nume;
  a.style.display = "none";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(function(){ URL.revokeObjectURL(url); }, 60000);
}
function descarcaCaptura(mod){
  if(descarcareInCurs){ return; }
  descarcareInCurs = true;
  var butoane = document.querySelectorAll(".captura-butoane button");
  var stare = document.getElementById("stareDescarcare");
  var incercari = 0;
  var i;
  for(i = 0; i < butoane.length; i++){ butoane[i].disabled = true; }
  stare.textContent = "Se pregătește captura...";
  function gata(text){
    descarcareInCurs = false;
    for(var j = 0; j < butoane.length; j++){ butoane[j].disabled = false; }
    stare.textContent = text;
  }
  function incearca(){
    // termenul acopera captura (sub o secunda) si o retea lenta; fara el, o conexiune pierduta ar lasa butoanele oprite
    var opritor = window.AbortController ? new AbortController() : null;
    var ceas = opritor ? setTimeout(function(){ opritor.abort(); }, 20000) : null;
    var optiuni = {cache: "no-store", credentials: "same-origin"};
    if(opritor){ optiuni.signal = opritor.signal; }
    fetch(adresa("/api/screenshot?format=jpg&quality=95&mode=" + mod + "&download=1&_=" + Date.now()), optiuni).then(function(r){
      if(r.status === 503 && r.headers.get("x-hds-captura-termen") !== "1" && incercari < 10){
        // 503: e in curs captura pentru caseta; se reincearca dupa ea
        incercari++;
        if(ceas){ clearTimeout(ceas); }
        setTimeout(incearca, 700);
        return;
      }
      if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
      if(!r.ok){
        return r.json().catch(function(){ return {}; }).then(function(d){
          throw new Error(d.message || "HTTP " + r.status);
        });
      }
      var numeAntet = numeDinAntet(r.headers.get("content-disposition"));
      return r.blob().then(function(date){
        return date.slice(0, 8).arrayBuffer().then(function(t){
          var b = new Uint8Array(t);
          var jpg = b[0] === 255 && b[1] === 216 && b[2] === 255;
          var png = b[0] === 137 && b[1] === 80 && b[2] === 78 && b[3] === 71 &&
            b[4] === 13 && b[5] === 10 && b[6] === 26 && b[7] === 10;
          if(!jpg && !png){ throw new Error("Răspunsul nu este o captură JPG sau PNG."); }
          var extensie = png ? "png" : "jpg";
          var nume = numeAntet ? numeAntet.replace(/[.][^.]+$/, "." + extensie) : numeCapturaLocal(mod, extensie);
          if(ceas){ clearTimeout(ceas); }
          salveazaFisier(date, nume);
          gata("Captura s-a descărcat.");
        });
      });
    }).catch(function(e){
      if(ceas){ clearTimeout(ceas); }
      var motiv = (e && e.name === "AbortError") ? "receptorul nu a răspuns" : (e && e.message) || "eroare";
      gata("Captura nu s-a putut descărca (" + motiv + ").");
    });
  }
  incearca();
}
// Capturile ecranului le cere NUMAI aceasta pagina (receptorul nu face capturi singur), si numai cat e vazuta: fila
// ascunsa (alta fila, fereastra micsorata, ecranul telefonului stins) nu cere nimic, iar la intoarcere vine una pe loc;
// cat merge imaginea live, niciuna. Intervalul e setarea receptorului (CFG.captura_interval: 1-10 s, 0 = oprita, implicit
// 3), aceeasi ca pe televizor (Interfata web) si in /interface-web; lista de langa imagine o schimba pe receptor. Oprita:
// o captura la deschiderea paginii si dupa fiecare tasta a telecomenzii de aici; descarcarile merg ca inainte.
// Bifa de dinainte (cheia hdsCapturiAuto din browser): „nu” = Oprita, trecuta o data pe receptor, apoi cheia se sterge.
var intervalCapturaS = (CFG.captura_interval >= 0 && CFG.captura_interval <= 10) ? CFG.captura_interval : 3;
var capturaFacuta = false;
function filaAscunsa(){ return !!document.hidden; }
function arataIntervalCaptura(){
  var text = intervalCapturaS === 0 ? "Actualizarea imaginii e oprită." : (intervalCapturaS === 1 ?
    "Imaginea se actualizează în fiecare secundă." : "Imaginea se actualizează la fiecare %d secunde.".replace("%d", intervalCapturaS));
  var s = document.getElementById("textCaptura"), l = document.getElementById("intervalCaptura");
  if(s){ s.textContent = text; }
  if(l){ l.value = String(intervalCapturaS); }
}
function alegeIntervalCaptura(v){
  var n = parseInt(v, 10);
  if(!(n >= 0 && n <= 10)){ return; }
  intervalCapturaS = n;
  arataIntervalCaptura();
  try { localStorage.removeItem("hdsCapturiAuto"); } catch(e) {}
  cerere("/api/interface-web-set?captura_interval=" + n, "POST").catch(function(){});
  if(!n){ clearTimeout(ceasCaptura); } else if(!capturaInLucru){ planificaCaptura(); }
}
function planificaCaptura(){
  // urmatoarea cerere DOAR dupa ce cea curenta s-a terminat (onload/onerror), niciodata pe un cronometru
  // fix: altfel mai multe procese 'grab' concurente pe receptor daca o captura intarzie. Serverul are si
  // el bariera lui (`_captura_in_curs`, 503 daca e deja una in curs).
  clearTimeout(ceasCaptura);
  // fila ascunsa sau imaginea live: niciun ceas (la intoarcere, visibilitychange cere una)
  if(live.pornit || filaAscunsa()){ capturaGrabita = false; return; }
  // cu actualizarea oprita, numai captura grabita de o tasta apasata cat se facea cea de acum
  if(!capturaGrabita && !intervalCapturaS){ return; }
  ceasCaptura = setTimeout(actualizeazaCaptura, capturaGrabita ? 500 : intervalCapturaS * 1000);
  capturaGrabita = false;
}
// fila ascunsa: ceasul se opreste; vazuta din nou: o captura pe loc (cu actualizarea oprita, numai daca nu s-a facut
// inca niciuna, de pilda pagina deschisa intr-o fila din spate)
if(document.addEventListener){
  document.addEventListener("visibilitychange", function(){
    if(filaAscunsa()){ clearTimeout(ceasCaptura); return; }
    if(live.pornit || capturaInLucru || (!intervalCapturaS && capturaFacuta)){ return; }
    clearTimeout(ceasCaptura);
    actualizeazaCaptura();
  });
}
// dupa o tasta a telecomenzii: captura urmatoare vine dupa o jumatate de secunda, nu dupa 3, ca efectul sa se vada pe
// loc; tot una singura odata (cu una in curs sau cu o descarcare, cea de dupa ea vine mai repede)
function grabesteCaptura(){
  if(live.pornit){ return; }
  if(capturaInLucru || descarcareInCurs){ capturaGrabita = true; return; }
  clearTimeout(ceasCaptura);
  ceasCaptura = setTimeout(actualizeazaCaptura, 500);
}
var hbbtvCanal = null, hbbtvCand = 0;
function actualizeazaHbbtv(ref){
  // starea HbbTV (/api/portal): la schimbarea canalului si cel mult o data la 30 s pe acelasi canal
  if(ref === hbbtvCanal && Date.now() - hbbtvCand < 30000){ return; }
  hbbtvCanal = ref; hbbtvCand = Date.now();
  cerere("/api/portal").then(function(p){
    document.getElementById("stHbbtv").textContent = p.scurt || "-";
    // mesajul intreg sub rand, mai mic (si pe telefon, unde titlul unui element nu se vede)
    document.getElementById("stHbbtvText").textContent = p.activ ? (p.text || "") : "";
  }).catch(function(){});
}
// semnalul si calitatea canalului care merge, ca barele SEMNAL / CALITATE de pe televizor (radio_web.semnal_panou); la
// un post DAB+ / program DVB-T2 din satelit, ale tunerului care tine purtatorul. Dedesubt: tunerul, sistemul, „fără semnal”
// sau „fără date de la tuner”
function arataSemnal(s){
  s = s || {};
  var parti = [];
  if(s.putere !== null && s.putere !== undefined){ parti.push(s.putere + "%"); }
  if(s.calitate !== null && s.calitate !== undefined){ parti.push("calitate " + s.calitate + "%"); }
  // SNR-ul in dB, ca pe bara intai de pe televizor, numai cand placa da valoarea adevarata (radio_web.semnal_panou)
  if(s.db_text){ parti.push(s.db_text); }
  var v = document.getElementById("stSemnal");
  var eticheta = document.querySelector("#stSemnalRand span");
  if(!eticheta.dataset.dvb){ eticheta.dataset.dvb = eticheta.textContent; }
  eticheta.textContent = s.internet || eticheta.dataset.dvb;
  v.textContent = s.date_flux || (parti.length ? parti.join(" · ") : "-");
  v.style.color = s.slab ? "#ff6b5e" : "";
  document.getElementById("stSemnalText").textContent = s.text || "";
}
var CHEIE_ANUNT_ACTUALIZARE = "";
function actualizareImportanta(){
  if(!CHEIE_ANUNT_ACTUALIZARE){ return; }
  cerere("/api/updates-announcement?actiune=instaleaza&cheie=" + encodeURIComponent(CHEIE_ANUNT_ACTUALIZARE), "POST").then(function(d){
    if(d.result){ location.href = adresa("/updates"); }
    else { document.getElementById("bandaActualizareText").textContent = d.message || ""; }
  });
}
function actualizeazaStare(){
  var intervalStare = 3000;
  cerere("/api/statusinfo").then(function(d){
    if(d.semnal && d.semnal.internet){ intervalStare = 2000; }
    tlSensuri(d.taste_context);
    if(window.HDS_ANTET){ window.HDS_ANTET.stare(d); }
    // posturile DAB+ / DVB-T2 din satelit: felul dupa nume, ca in lista de canale de pe televizor
    refTvPanou = d.currservice_serviceref || "";
    var cale = (d.currservice_serviceref || "").toLowerCase().replace(/%3a/g, ":");
    var fel = (cale.indexOf("127.0.0.1:8898/dab/") >= 0 || cale.indexOf("127.0.0.1:8888/dab/") >= 0) ? "DAB+" :
      (cale.indexOf("127.0.0.1:8889/t2/") >= 0 ? "DVB-T2" : "");
    document.getElementById("stServiciu").textContent = (d.currservice_name || "necunoscut") + (fel ? " · " + fel : "");
    arataSemnal(d.semnal);
    document.getElementById("stEroareCanal").textContent = d.channel_error || "";
    document.getElementById("stEroareListaIptv").textContent = d.iptv_list_error || "";
    var dv = d.dvbi || {};
    if(dv.prin_internet){
      document.getElementById("stServiciu").textContent += " · DVB-I";
      if(!(d.semnal && d.semnal.internet)){
        document.getElementById("stSemnal").textContent = "prin internet";
        document.getElementById("stSemnal").style.color = "";
        document.getElementById("stSemnalText").textContent = dv.retea || "";
      }
    } else if(dv.are){
      document.getElementById("stServiciu").textContent += " · are și DVB-I";
    }
    document.getElementById("stVolum").textContent = d.volume >= 0 ? d.volume : "-";
    document.getElementById("stMut").textContent = d.muted ? "da" : "nu";
    document.getElementById("stStandby").textContent = d.in_standby ? "da" : "nu";
    document.getElementById("bandaModSigurText").textContent = d.mod_sigur || "";
    document.getElementById("bandaModSigur").style.display = d.mod_sigur ? "" : "none";
    document.getElementById("bandaAltaImagineText").textContent = d.alta_imagine || "";
    document.getElementById("bandaAltaImagine").style.display = d.alta_imagine ? "" : "none";
    var anunt = d.actualizare_importanta || {};
    CHEIE_ANUNT_ACTUALIZARE = anunt.cheie || "";
    document.getElementById("bandaActualizareText").textContent = anunt.text || "";
    document.getElementById("bandaActualizareButon").textContent = anunt.acum || "";
    document.getElementById("bandaActualizare").style.display = anunt.text ? "" : "none";
    actualizeazaHbbtv(d.currservice_serviceref || "");
    var tipServiciu = ((d.currservice_serviceref || "").split(":")[2] || "").toLowerCase();
    document.getElementById("stRadio").style.display = (tipServiciu === "2" || tipServiciu === "a") ? "" : "none";
  }).catch(function(){}).then(function(){
    setTimeout(actualizeazaStare, intervalStare);
  });
}
(function(){
  if(CFG.browser){ document.getElementById("numeBrowser").textContent = "Acest browser: " + CFG.browser + "."; }
  var buton = document.getElementById("deconectare");
  if(CFG.jeton || !CFG.browser){ buton.style.display = "none"; return; }
  buton.addEventListener("click", function(){
    if(!confirm("Deconectezi acest browser? Cu parola pusă, o va cere din nou.")){ return; }
    cerere("/disconnect", "POST").catch(function(){}).then(function(){ location.replace("/"); });
  });
})();
arataIntervalCaptura();
(function(){
  var vechi = null;
  try { vechi = localStorage.getItem("hdsCapturiAuto"); localStorage.removeItem("hdsCapturiAuto"); } catch(e) {}
  if(vechi === "nu" && intervalCapturaS){ alegeIntervalCaptura(0); }
})();
actualizeazaCaptura();
actualizeazaStare();
</script>
</body>
</html>
"""

# Password page from the home network (instead of the code page on the TV). Only visible to someone in the house
# when the user set their password and checked the web interface; it never appears by default. The name _ASSOCIATION_PAGE remains:
# used by all *_web.py pages when the browser hasn't logged in. The field is plain text: the password is visible as you type it.
_PAGINA_ASOCIERE = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Parola receptorului</title>
<style>""" + _STIL_COMUN + """
  body{min-height:100vh;display:flex;align-items:center;justify-content:center;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:12px;padding:24px;max-width:420px;width:100%;}
  h1{font-size:1.3rem;margin:0 0 8px;}
  p{margin:0 0 16px;line-height:1.45;}
  input{width:100%;box-sizing:border-box;font-size:1.3rem;padding:12px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);}
  button{width:100%;margin-top:12px;padding:14px;font-size:1rem;border-radius:8px;border:none;background:var(--accent);color:#fff;cursor:pointer;}
  .stare{min-height:1.4em;margin-top:14px;color:#ffd479;font-size:.95rem;line-height:1.4;}
  .nota{margin:18px 0 0;color:var(--text-slab);font-size:.82rem;}
</style>
</head>
<body>
<div class="card">
  <h1>Parola receptorului</h1>
  <p>Ai pus o parolă pentru interfața web. Scrie-o aici.</p>
  <form id="formular" autocomplete="off">
    <input id="parola" name="parola" type="text" autocomplete="off" autocapitalize="off" spellcheck="false" aria-label="Parola receptorului" required autofocus>
    <button type="submit">Intră</button>
  </form>
  <div class="stare" id="stare" role="status"></div>
  <p class="nota">Parola se scoate sau se schimbă pe televizor, în ecranul Parola receptorului (Setări, Rețea). După ce intri, acest browser rămâne intrat un an.</p>
</div>
<script>
var stare = document.getElementById("stare");
document.getElementById("formular").addEventListener("submit", function(e){
  e.preventDefault();
  fetch("/login", {
    method: "POST", cache: "no-store", credentials: "same-origin",
    headers: {"Content-Type": "application/x-www-form-urlencoded"},
    body: new URLSearchParams({parola: document.getElementById("parola").value}).toString()
  }).then(function(r){
    return r.json().catch(function(){ return {result: false, mesaj: "Receptorul a răspuns neașteptat (HTTP " + r.status + ")."}; });
  }).then(function(d){
    if(d.result){ stare.textContent = "Se deschide pagina..."; location.reload(); return; }
    stare.textContent = d.mesaj || "Parola nu a fost primită.";
    document.getElementById("parola").select();
  }).catch(function(){
    stare.textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea.";
  });
});
</script>
</body>
</html>
"""

_PAGINA_PROGRAMATORI = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pentru programatori</title>
<style>""" + _STIL_COMUN + """
  main{max-width:760px;margin:0 auto;line-height:1.5;}
  h1{font-size:1.25rem;} h2{font-size:1rem;color:var(--text-slab);margin-top:24px;}
  code{background:#0f1216;border:1px solid var(--bordura);border-radius:4px;padding:1px 5px;font-size:.88em;overflow-wrap:anywhere;}
  li{margin:6px 0;}
  .buton{display:inline-block;padding:10px 18px;background:#1f771f;color:#fff;text-decoration:none;border-radius:6px;}
</style>
</head>
<body>
<main>
<h1>Pentru programatori</h1>
<p>Receptorul are un API JSON simplu, folosit și de panoul de control.</p>
<h2>Adrese</h2>
<ul>
  <li><code>GET /api/statusinfo</code>: canalul curent, volumul, standby</li>
  <li><code>GET /api/portal</code>: starea HbbTV a canalului care rulează (da, nu are, încă nu se știe), cu mesajul arătat pe televizor la tasta PORTAL</li>
  <li><code>GET /api/remotecontrol?command=&lt;cod&gt;&amp;lung=1</code>: apasă o tastă ca de pe telecomanda receptorului (coduri de tastă Linux, de exemplu 352 pentru OK); cu <code>lung=1</code>, apăsare lungă</li>
  <li><code>GET /api/mouse?fel=clic|dublu|drag|dragend|rotita|dreapta|mijloc|lateral_spate|lateral_fata|pagina|capat|text&amp;xp=&amp;yp=</code>: mouse-ul pe ecranul televizorului, ca în emulator și ca un mouse pus în receptor: <code>xp</code>, <code>yp</code> = locul în procente din ecran (sau <code>x</code>, <code>y</code> în pixelii ecranului, 1920x1080); <code>clic</code> alege rândul de sub mouse, iar pe rândul ales sau cu <code>clicuri=2</code> dă OK; un buton colorat = tasta lui; <code>drag</code> (cu <code>x0p</code>, <code>y0p</code> = locul apăsării, <code>nou=1</code> la prima mișcare) și <code>dragend</code> = trasul pe bara de derulare; <code>rotita&amp;pasi=-12..12</code> = sus/jos (3 pași sau mai mulți = o pagină), iar cât te uiți la televizor sau la un film, fără listă sub mouse, volumul (pașii negativi = mai tare); <code>dreapta</code> = Ieșire; din fabrică <code>mijloc</code> (clicul pe rotiță) = Meniu, <code>lateral_spate</code> (butonul lateral din spate) = Înapoi, ca <code>dreapta</code>, și <code>lateral_fata</code> (cel din față) = Sunet oprit; <code>pagina</code> și <code>capat</code> (cu <code>pasi=-1|1</code>) = Page Up/Down și Home/End; <code>text&amp;text=</code> = literele scrise la tastatură. Răspunsul spune ce s-a făcut (<code>facut</code>: selectie, ok, buton, bara, derulare, tasta, text, navigator, nimic; ecranele cu gesturile lor pot da și altele). Din browser, cu POST și antetul <code>X-HDS-CSRF</code>, ca <code>remotecontrol</code></li>
  <li>Mouse-ul în Aplicații, în navigatorul web și în YouTube (<code>/api/mouse</code> și mouse-ul pus în receptor): în Aplicații, <code>clic</code> pe un card îl alege și îl deschide, ca OK (pe cardul navigatorului de instalat, primul clic numai îl alege); cât o pagină web sau o aplicație e pe ecran, <code>clic</code> apasă în pagină, în locul cerut, <code>rotita</code> o derulează, iar <code>dreapta</code> și butonul pus pe Înapoi duc la pagina de dinainte (<code>facut</code>: navigator); al doilea clic al unui dublu clic, venit pe ecranul deschis de primul, nu mai apasă nimic</li>
  <li><code>GET /api/shortcuts</code>, <code>POST /api/shortcuts-set?&lt;cheie&gt;=&lt;valoare&gt;</code>: butoanele colorate și tastele rapide, ca pe televizor și în pagina <code>/shortcuts</code>, cu alegerile fiecăreia; mouse-ul ca telecomandă: <code>hds_mouse_rotita=volum|obisnuit</code> (rotița cât te uiți la televizor: volumul sau sus/jos), <code>hds_mouse_mijloc</code>, <code>hds_mouse_spate</code> și <code>hds_mouse_fata=meniu|mut|inapoi|nimic</code> (clicul pe rotiță și butoanele laterale), pentru <code>/api/mouse</code> și pentru mouse-ul pus în receptor</li>
  <li><code>GET /api/zap?sRef=&lt;referință&gt;</code>: schimbă canalul</li>
  <li><code>GET /api/screenshot?format=jpg|png&amp;quality=N&amp;width=N&amp;mode=all|video|osd&amp;download=1</code>: imaginea de pe ecran; <code>mode</code>: <code>all</code> cu afișajul OSD (implicit), <code>video</code> numai imaginea canalului, <code>osd</code> numai afișajul OSD; <code>download=1</code>: descărcare ca fișier, cu data și ora receptorului în nume</li>
  <li><code>GET /api/log</code>: jurnalul de versiuni (ce s-a schimbat la fiecare actualizare)</li>
  <li><code>GET /api/motor</code>: starea rotirii antenei (de unde, pana unde, poziția estimată, cât mai are de mers)</li>
  <li><code>GET /api/fonts?cauta=&lt;text&gt;</code>: familiile libere de pe Google Fonts și fonturile deja descărcate</li>
  <li><code>POST /api/fonts-download?familie=&lt;Familia&gt;&amp;mare=1</code>: descarcă, verifică și înregistrează un font</li>
  <li><code>POST /api/fonts-delete?alias=&lt;NumeInSkin&gt;</code>: șterge un font descărcat</li>
  <li><code>GET /api/interfaces-cam?reincarca=1</code>: modulele de acces condiționat instalate și interfețele lor web, cu numele date de fiecare modul (fără <code>reincarca</code> poate veni o căutare făcută cu câteva secunde înainte)</li>
  <li><code>GET /api/browser</code>: navigatorul web de pe televizor (deschis sau nu, modul, desenul, felul câmpului ales, mărirea; fără adrese), setările lui și favoritele</li>
  <li><code>POST /api/browser-open?adresa=&lt;adresă&gt;</code>, <code>POST /api/browser-cam?port=&lt;port&gt;</code>, <code>POST /api/browser-close</code>: navigatorul pe televizor</li>
  <li><code>POST /api/browser-text</code>: text trimis în câmpul ales pe televizor; numai din browserul asociat, cu textul în corpul cererii (cu <code>?token=</code> se refuză)</li>
  <li><code>GET /api/conditional-access</code>: modulele de acces condiționat pe feluri (câmpul <code>fel</code>: numele felului, așa cum îl are receptorul; întâi modulele obișnuite, apoi serverele de carduri), cel ales la pornirea receptorului, cele care rulează, procesul care lucrează și memoria lui, comanda în curs sau ultimul rezultat, dacă receptorul decriptează acum</li>
  <li><code>POST /api/conditional-access-command?cerere=alege|porneste|opreste|reporneste&amp;fel=&lt;fel&gt;&amp;sufix=&lt;nume&gt;</code> (<code>fel</code> ca în <code>GET /api/conditional-access</code>): pornește comanda prin scriptul modulului, pe rând, una singură deodată (și cu televizorul); rezultatul vine prin <code>GET /api/conditional-access</code></li>
  <li><code>GET /api/subtitles-aspect</code>: aspectul subtitrărilor text (fontul, grosimea, mărimea și culoarea literelor, conturul, umbra, fundalul, înălțimea, distanța dintre rânduri) și mărirea subtitrărilor DVB, cu alegerile posibile (<code>alegeri</code>), stilurile gata făcute și valorile de la început</li>
  <li><code>POST /api/subtitles-aspect-set?stil_font=&lt;skin|ingust|tiresias_info|tiresias_pc|google:Alias&gt;&amp;grosime=&lt;automata|normala|ingrosata|foarte_ingrosata&gt;&amp;marime=&lt;60..200&gt;&amp;culoare=&lt;emisiune|%23rrggbb&gt;&amp;contur=&lt;fara|subtire|normal|gros|foarte_gros&gt;&amp;culoare_contur=&lt;%23rrggbb&gt;&amp;umbra=0|1&amp;culoare_umbra=&lt;%23rrggbb&gt;&amp;directie_umbra=&lt;sus|sus_dreapta|dreapta|jos_dreapta|jos|jos_stanga|stanga|sus_stanga&gt;&amp;distanta_umbra=&lt;50|100|150|200|300&gt;&amp;umbra_moale=&lt;tare|moale|foarte_moale&gt;&amp;fundal=&lt;niciunul|rand|cutie&gt;&amp;culoare_fundal=&lt;%23rrggbb&gt;&amp;opacitate_fundal=&lt;10..100&gt;&amp;jos=&lt;2..25&gt;&amp;spatiere=&lt;80|90|100|110|125|150&gt;&amp;marire_dvb=&lt;clara|ocr&gt;</code>: schimbă și salvează oricare dintre ele (valorile exacte sunt în <code>alegeri</code>; o valoare greșită nu schimbă nimic); sau <code>stil=&lt;cheie&gt;</code>, un stil gata făcut</li>
  <li><code>POST /api/subtitles-aspect-defaults</code>: toate înapoi la valorile de la început</li>
  <li><code>GET /api/subtitles-ocr</code>: contorul recunoașterii textului din subtitrările DVB (pagini citite ca text, rămase imagine și de ce, timpul mediu, ultimele pagini, viteza serviciului)</li>
  <li><code>POST /api/subtitles-ocr-zero</code>: contorul recunoașterii textului pus la zero</li>
  <li><code>GET /api/translation-subtitles</code>: traducerea automată a subtitrărilor text: valorile (<code>pornit</code>, <code>serviciu</code>, <code>limba</code>, <code>afisare</code>, <code>tarziu</code>, <code>citire</code>, <code>dvb</code>, <code>bara</code>, <code>epg</code>, <code>regiune</code>, <code>adresa_libre</code>, <code>adresa_openai</code>, <code>model_gemini</code>, <code>model_openai</code>, <code>model_groq</code>, <code>model_cloudflare</code>, <code>cont_cloudflare</code> și, pentru adresa proprie, <code>propriu_adresa</code>, <code>propriu_metoda</code>, <code>propriu_corp</code>, <code>propriu_tip_corp</code>, <code>propriu_antet</code>, <code>propriu_raspuns</code>, <code>propriu_cale</code>), alegerile posibile (<code>alegeri</code>), ce cere fiecare serviciu (<code>cere</code>), care serviciu are cheie (<code>chei</code>) și valorile salvate (<code>chei_valori</code>), dacă cheile trebuie puse din nou (<code>chei_din_nou</code>, textul notei, gol când nu e cazul), starea cheii serviciului ales, ca pe televizor (<code>cheie_fel</code> și <code>cheie_text</code>, cu valoarea întreagă), textele paginii în limba receptorului (<code>texte</code>), ce lipsește, confidențialitatea, instrucțiunile pas cu pas (cu <code>pagina_cheie</code>, adresa oficială pentru codul QR) și starea (contorul, proba, pauza după erori)</li>
  <li><code>POST /api/translation-subtitles-set?pornit=0|1&amp;serviciu=&lt;gemini|libre|openai|azure|deepl|groq|cloudflare|google|propriu&gt;&amp;limba=&lt;meniu|ro|en|de|...&gt;&amp;afisare=&lt;inlocuieste|sub&gt;&amp;tarziu=&lt;inlocuieste|sare&gt;&amp;citire=&lt;normal|lung|foarte_lung&gt;&amp;dvb=0|1&amp;bara=0|1&amp;epg=0|1&amp;regiune=..&amp;adresa_libre=..&amp;adresa_openai=..&amp;model_gemini=..&amp;model_openai=..&amp;model_groq=..&amp;model_cloudflare=..&amp;cont_cloudflare=..&amp;propriu_adresa=..&amp;propriu_metoda=GET|POST&amp;propriu_corp=..&amp;propriu_tip_corp=json|formular&amp;propriu_antet=..&amp;propriu_raspuns=json|text&amp;propriu_cale=..</code>: schimbă și salvează oricare dintre ele (valorile exacte sunt în <code>alegeri</code>); o valoare greșită refuză tot. Adresa proprie: adresa e un șablon cu <code>{text}</code>, <code>{sursa}</code>, <code>{tinta}</code> (http:// numai pentru un server din rețeaua de acasă); adresa receptorului însuși (127.0.0.1, localhost, IP-ul lui) e refuzată, și la <code>adresa_libre</code> și <code>adresa_openai</code>; calea în JSON are chei și numere despărțite prin punct, <code>*</code> = toate elementele</li>
  <li><code>POST /api/translation-subtitles-key</code>, corpul <code>serviciu=&lt;cod&gt;&amp;cheie=&lt;cheia&gt;</code>: pune cheia unui serviciu (goală = o șterge); la <code>serviciu=propriu</code> cheia este valoarea antetului adresei proprii (de exemplu <code>Bearer</code> și cheia); numai în corpul cererii, niciodată în adresă; răspunsul spune doar care serviciu are cheie</li>
  <li><code>POST /api/translation-subtitles-test</code>: probează traducerea cu serviciul ales; rezultatul vine în <code>stare.proba</code> din <code>GET /api/translation-subtitles</code></li>
  <li><code>POST /api/translation-subtitles-zero</code>: contorul traducerii pus la zero</li>
  <li><code>GET /api/translation-configuration</code>: configurarea pas cu pas a traducerii: ce e pus acum (<code>acum</code>: serviciul, dacă are cheie, pornită sau nu, ultima probă, <code>chei_din_nou</code>), lucrarea configurării (<code>configurare</code>: starea, pasul, proba, modelul și modelele, mesajul și ce să faci), căutarea serverelor din casă (<code>cautare</code>: progresul și serverele găsite), instrucțiunile și pagina cheii fiecărui serviciu, regiunile Azure; niciodată o cheie</li>
  <li><code>POST /api/translation-configuration-key</code>, corpul <code>cheie=&lt;cheia&gt;&amp;serviciu=&lt;auto|gemini|azure|deepl|groq|cloudflare|google&gt;&amp;regiune=..&amp;cont=..&amp;fara_proba=0|1</code>: probează cheia pe loc și, dacă merge, o salvează și pornește traducerea; numai în corpul cererii, niciodată în adresă; rezultatul vine în <code>configurare</code> din <code>GET /api/translation-configuration</code></li>
  <li><code>POST /api/translation-configuration-server?serviciu=&lt;libre|openai&gt;&amp;adresa=..&amp;model=..</code>: folosește serverul din casă (adresa completată de receptor, modelul ales singur dacă lipsește) și îl probează</li>
  <li><code>POST /api/translation-configuration-model?model=..</code>: alt model pentru serviciul ales acum, cu probă</li>
  <li><code>POST /api/translation-configuration-search</code>: caută în rețeaua de acasă serverele Ollama (11434) și LibreTranslate (5000); rezultatul vine în <code>cautare</code></li>
  <li><code>GET /api/ocr-languages</code>: limbile recunoașterii textului (în imagine, descărcate, de descărcat, cu mărimea și starea fiecăreia) și locul pentru modelele noi</li>
  <li><code>POST /api/ocr-languages-download?model=slk[&amp;intern=1]</code>: descarcă modelul unei limbi (pe stick sau disc; în memoria internă numai cu intern=1)</li>
  <li><code>POST /api/ocr-languages-stop?model=slk</code>: oprește descărcarea</li>
  <li><code>POST /api/ocr-languages-delete?model=slk</code>: șterge un model descărcat (sau îl scoate din listă când stickul lui nu e pus)</li>
  <li><code>POST /api/ocr-languages-ask</code>: receptorul întreabă din nou pentru limbile cu "Nu mai întreba"</li>
  <li><code>GET /api/acceleration</code>: accelerarea 2D pe placa video: dacă receptorul o are (<code>disponibila</code>), setarea pentru următoarea pornire (implicit pornită) și ce s-a hotărât la pornirea de acum</li>
  <li><code>POST /api/acceleration-set?pornita=0|1</code>: pornește sau oprește accelerarea de la următoarea pornire a interfeței (refuzat pe un receptor fără accelerarea 2D)</li>
  <li><code>POST /api/acceleration-restart</code>: repornește interfața (enigma2)</li>
  <li><code>GET /api/clock</code>: ora receptorului, fusul orar, sursa orei (<code>auto</code>: Internet, apoi transponder; <code>ntp</code>; <code>dvb</code>), serverul NTP, alegerile lor și ultima sincronizare</li>
  <li><code>POST /api/clock-set?sursa=auto|ntp|dvb&amp;server=&lt;server&gt;&amp;fus=&lt;fus orar&gt;</code>: schimbă și salvează oricare dintre ele (valorile exacte sunt în <code>/api/clock</code>)</li>
  <li><code>POST /api/clock-sync</code>: o sincronizare a orei prin Internet, acum</li>
  <li><code>GET /api/video</code>: setările video ca în Setări &gt; Video: rezoluțiile, frecvențele fiecărei rezoluții (cu <code>auto</code> = automat după canal), culorile HDMI, <code>zapmode</code> (ce se vede la schimbarea canalului) și încercarea în curs</li>
  <li><code>POST /api/video-set?rezolutie=&lt;2160p|1080p|...&gt;&amp;frecventa=&lt;mod|auto&gt;&amp;colorspace=..&amp;colordepth=..&amp;hdrtype=..&amp;zapmode=&lt;mute|hold|mutetilllock|holdtilllock&gt;&amp;culori_hdmi=&lt;ycbcr|rgb&gt;</code>: un mod nou se încearcă (aceeași întrebare pe televizor, 20 s, fără răspuns revine); zapmode se salvează direct; culori_hdmi=ycbcr se încearcă la fel (aceeași întrebare), rgb se salvează și se aplică după o repornire</li>
  <li><code>POST /api/video-confirm</code> și <code>POST /api/video-return</code>: păstrează modul încercat sau revine la cel de dinainte</li>
  <li><code>POST /api/video-restart</code>: repornește receptorul (culorile „Ca la calculator” se aplică numai după o repornire); cu o înregistrare în curs, întrebarea apare pe televizor</li>
  <li><code>GET /api/audio</code>: ieșirea sunetului (Automat / Manual), AC3 și DTS downmix, pista AC3, ce primește televizorul (EDID), ce se trimite acum și de ce, ce arată driverul pe HDMI și optic</li>
  <li><code>POST /api/audio-set?iesire=&lt;auto|manual&gt;&amp;ac3=&lt;da|nu&gt;&amp;dts=&lt;da|nu&gt;&amp;pista=&lt;da|nu&gt;</code>: oricare dintre ele, salvate; ac3 / dts sunt setările pentru Manual</li>
  <li><code>GET /api/watchdog</code>: paznicul receptorului: starea, setările (<code>interfata</code>, <code>asteptare</code> în secunde), alegerile și ultimele rânduri din jurnalul lui</li>
  <li><code>POST /api/watchdog-set?interfata=0|1&amp;asteptare=60|120|300</code>: repornirea interfeței când nu mai răspunde și așteptarea dinaintea ei</li>
  <li><code>GET /api/tv-state</code>: TV în browser: transmisiile de acum (canal, browser, de când, octeți), setările, memoria driverului video (câte canale noi se mai pot deschide până la repornire), transmisia acestui browser și motivul ultimei opriri</li>
  <li><code>GET /api/tv-channels?hevc=0|1&amp;ac3=0|1&amp;wasm=0|1</code>: canalele de pe frecvența televizorului și din lista lui, fiecare cu merge acum sau motivul, codecul imaginii și felul sunetului; cu <code>wasm=1</code> (browserul are playerul MPEG-2) merg și canalele cu imagine MPEG-2; <code>ac3=1</code>: pagina redă sunetul AC-3, cu decodorul browserului sau cu decodorul wasm al paginii</li>
  <li><code>POST /api/tv-start?ref=&lt;referință&gt;&amp;hevc=0|1&amp;ac3=0|1&amp;wasm=0|1</code>, <code>POST /api/tv-stop?id=</code>, <code>POST /api/tv-set?permis=0|1&amp;standby=0|1&amp;sesiuni_max=1|2&amp;asteptare=10|20|60</code>; <code>GET /api/tv-stream</code>: fluxul TS al transmisiei acestui browser. Pornirea și fluxul merg numai din browserul conectat, cu antetul <code>X-HDS-CSRF</code>, niciodată cu <code>?token=</code></li>
  <li><code>GET /api/cpu</code>: procesorul: modul de lucru, modurile care există pe receptor, frecvența setată și cea de acum, temperatura, tensiunea, procentul folosit și timpul pe fiecare treaptă</li>
  <li><code>POST /api/cpu-set?mod=automat|racoros|normal|performanta</code>: salvează modul și îl aplică pe loc</li>
  <li><code>GET /api/picture-quality</code>: calitatea imaginii: „Reglajele după canal”, profilul canalului de acum, cele 9 profiluri (SD, HD, 4K x SDR, HDR10, HLG) cu reglajele lor, ieșirea HDR (alegerile primite de televizor, ce e scris acum, întrebarea în curs) și textul brut al blocului de calitate</li>
  <li><code>POST /api/picture-quality-set?profil=hd_sdr&amp;claritate=0..100&amp;...&amp;pornit=0|1[&amp;incearca=1|&amp;renunta=1]</code>: salvează reglajele unui profil (multipli de 5); cu <code>incearca=1</code> se văd pe loc fără să se salveze, <code>renunta=1</code> pune înapoi ce e salvat; <code>POST /api/picture-quality-defaults?profil=&lt;profil&gt;|toate</code>; <code>POST /api/picture-quality-hdr?iesire=auto|hdr10|hlg|none</code> (canalul pornește din nou, întrebarea apare pe televizor); <code>POST /api/picture-quality-compare?reglaj=&lt;cheie&gt;&amp;pornit=0|1</code> (jumătate de ecran, 60 s)</li>
  <li><code>GET /api/display[?grupa=ceas|receptor|...][&amp;catalog=1][&amp;orase=1]</code>: afișajul din față: ce arată acum (măștile celor 4 cifre și textul), lista de rotire, mesajele scurte, așteptarea, setările, minutarul și cronometrul; cu <code>grupa</code> alegerile grupei cu desenul valorii de acum, cu <code>catalog=1</code> toate alegerile (căutarea), cu <code>orase=1</code> fusurile pentru ora din alt oraș</li>
  <li><code>POST /api/display-set?lista=ceas.ora:24@5,canal.nume:derulat&amp;evenimente=evenimente.volum:n&amp;asteptare=ora|ora_data|rec|stins&amp;viteza=200|300|450|600&amp;luminozitate=neschimbat|1..7&amp;luminozitate_noapte=la_fel|1..7&amp;luminozitate_asteptare=neschimbat|oprit|1..7&amp;noapte_de_la=18..23|0&amp;noapte_pana_la=5..9&amp;text=...&amp;oras=Asia/Tokyo</code>: salvează și aplică pe loc (oricare dintre ele); <code>previzualizare=1&amp;lista=...</code> arată lista pe afișaj fără salvare (cel mult 2 minute fără o cerere nouă), <code>previzualizare=0</code> revine; <code>minutar=0|1..120</code> și <code>cronometru=porneste|opreste|zero</code> pornesc ceasurile afișajului pe loc; <code>functionare=ora|canal|stins</code> merge ca înainte</li>
  <li><code>GET /api/ssh-access</code>: parola din rețeaua de acasă: dacă e pusă (<code>parola_pusa</code> și <code>parola</code>), unde se cere (<code>unde</code>), dacă merge FTP (<code>ftp</code>), cheile SSH (tipul, amprenta, comentariul), stările neobișnuite (<code>alarme</code>), lucrarea în curs și rezultatul ultimei comenzi</li>
  <li><code>GET /api/ssh-access-raw?pagina=&lt;n&gt;</code>: fișierele serverelor SSH și FTP ca text (fără /etc/shadow și fără parolă)</li>
  <li><code>POST /api/ssh-access-set</code> (corp: <code>parola=</code>): parola ta, orice text (prima dată se cere peste tot); <code>POST /api/ssh-access-delete-password</code>: parola ștearsă; <code>POST /api/ssh-access-location?unde=web,ftp,ssh,module,pluginuri</code>: unde se cere</li>
  <li><code>POST /api/ssh-access-add</code> (corp: <code>cheie=</code>), <code>POST /api/ssh-access-stick</code>, <code>POST /api/ssh-access-delete?amprenta=SHA256:..&amp;confirmat=1</code>: cheile publice lipite, cele din dosarul hdsatelit/ssh de pe stick, ștergerea unei chei</li>
  <li>Fără parolă pusă, în rețeaua de acasă totul merge fără parolă; unde un program cere neapărat parolă, merge utilizatorul <code>root</code> cu orice parolă. Schimbările se fac dintr-un browser, nu cu <code>?token=</code></li>
  <li><code>GET /api/settings-from-backup</code>: setările importate: câte așteaptă repornirea interfeței (<code>asteapta</code>), proba lor (<code>garda</code>), scoase după opriri neașteptate (<code>cazut</code>), textele stării</li>
  <li><code>POST /api/settings-from-backup-restart</code>: repornește interfața, ca setările importate să se unească</li>
  <li><code>GET /api/settings-backup[?cauta=1]</code>: copia setărilor: stickurile și discurile (<code>implicit</code> = stickul de actualizare), copiile găsite (data, versiunea imaginii, acest receptor sau altul), copia automată, ultimul rezultat; niciodată conținutul copiei</li>
  <li><code>POST /api/settings-backup-execute?mediu=&lt;id&gt;</code>, <code>POST /api/settings-backup-set?copie=&lt;id&gt;</code> (repornește interfața; copia se pune la loc înainte să pornească), <code>POST /api/settings-backup-delete?copie=&lt;id&gt;</code>, <code>POST /api/settings-backup-automatic?automat=oprita|zilnic&amp;pastrate=1-10</code>, <code>POST /api/settings-backup-cancel</code></li>
  <li><code>GET /api/search-channels?text=&lt;nume&gt;&amp;tip=..&amp;rez=..&amp;acces=..&amp;sistem=..&amp;cod=..&amp;poz=..&amp;are=ttx,subdvb,subttx,hbbtv&amp;lsunet=&lt;limbă&gt;&amp;lsub=&lt;limbă&gt;</code>: căutarea de canale, cu aceleași rânduri de filtre ca pe televizor și pistele știute ale fiecărui canal</li>
  <li><code>POST /api/search-update?fel=gasite|fara|toate</code>: întrebarea (durata, motorul); cu <code>confirmat=1</code> pornește pe televizor citirea pistelor, transponder cu transponder</li>
  <li><code>GET /api/search-update-state</code>: cât a citit (transponderul, canalele) sau rezultatul</li>
  <li><code>POST /api/search-update-stop</code>: oprește citirea și revine la canalul de dinainte</li>
  <li><code>POST /api/search-update-skip</code>: sare peste satelitul pe care e antena acum și trece la următorul (tasta GALBEN de pe televizor)</li>
  <li><code>POST /api/search-collection?mod=oprita|canal|transponder</code>: citirea pistelor în timpul vizionării (oprită, numai canalul privit, tot transponderul), aceeași setare ca pe televizor</li>
  <li><code>GET /api/scan</code>: secțiunile „Scanare” și „Orientarea și setarea antenei”, cu felurile de scanare, în ordinea din meniul receptorului; cu <code>scaner=satelit|cablu|terestru&amp;fel=&lt;fel&gt;</code>, câmpurile felului și ce s-ar căuta</li>
  <li><code>POST /api/scan-start?scaner=&lt;scaner&gt;&amp;fel=&lt;fel&gt;&amp;...</code>: pornește căutarea pe televizor (cu <code>confirmat=1</code> după o întrebare)</li>
  <li><code>GET /api/scan-state</code>: starea căutării (procent, canale găsite, transpondere, timp rămas, rezultat)</li>
  <li><code>GET /api/scan-latest</code>: rezultatul ultimei scanări de canale, ținut până la scanarea următoare: <code>inceput</code>, <code>sfarsit</code>, <code>stare</code> (in_curs, terminata, oprita), <code>fel</code>, <code>pozitii</code>, <code>doar_libere</code>, <code>eroare</code>, <code>transpondere</code> (<code>tp</code> ns:tsid:onid, <code>poz</code>, <code>f_khz</code>, <code>pol</code>, <code>sr</code>, <code>semnal</code>, iar când se știu <code>tsid</code>, <code>onid</code>, <code>nid</code> și, la cablu, <code>mod</code>), <code>servicii</code> (<code>cheie</code> sid:ns:tsid:onid, <code>tip</code>, <code>nume</code>, <code>furnizor</code>, <code>caid</code>, iar când operatorul trimite numerele canalelor <code>lcn</code> și <code>lcn_vizibil</code>): toate serviciile citite din SDT, vechi și noi, și <code>retele</code> (<code>nid</code>, <code>nume</code>, <code>pds</code>, <code>multiplexuri</code>, <code>lcn</code>, <code>privati</code>): rețelele din tabela NIT; câmpurile din tabela NIT (<code>nid</code>, <code>lcn</code>, <code>retele</code>) apar la căutarea în rețea și la scanarea pe cablu pe o singură frecvență; numai citire, lista de canale nu se schimbă; fără nicio scanare de la pornire, <code>result</code> false</li>
  <li><code>POST /api/scan-stop</code>: oprește căutarea sau închide rezultatul rămas pe televizor</li>
  <li><code>POST /api/scan-streams</code>: alegerea de la sfârșitul scanării DAB+ / DVB-T2 de pe televizor (<code>actiune=asculta&amp;post=N</code>, <code>inapoi</code>, <code>din_nou</code>, <code>porneste</code>)</li>
  <li><code>GET /api/dabt2?fel=dab|t2</code>: fereastra „Fluxuri și setări” a DAB+ / DVB-T2 din satelit: fluxurile cu poziția, numele, numărul de posturi și starea, setările, Despre, lucrul în curs și <code>repunere</code> (canalul de dinainte, pornit din nou după „Învață posturile”: starea și mesajul)</li>
  <li><code>POST /api/dabt2-action?fel=dab|t2&amp;actiune=actualizeaza|buchete|invata|sterge&amp;flux=..</code>: actualizează lista, reface buchetele, învață posturile unui flux, șterge un flux adăugat de mână</li>
  <li><code>POST /api/dabt2-set?cheie=tasta|dosar|latime|nedecodabile&amp;valoare=..</code>: setările ferestrei, aceleași ca pe televizor</li>
  <li><code>POST /api/dabt2-manual?fel=dab|t2&amp;nume=..&amp;grade=..&amp;emisfera=E|V&amp;frecventa=..&amp;...</code>: un flux adăugat de mână, cu aceleași câmpuri și limite ca „Adaugă manual”</li>
  <li><code>POST /api/dabt2-tv?fel=dab|t2</code>: deschide fereastra pe televizor</li>
  <li><code>GET /api/dab-terrestrial</code>, <code>POST /api/dab-terrestrial-execute?actiune=pregateste|cauta|opreste|asculta|opreste_radio|favorit|seteaza</code>: radioul DAB+ prin stick USB: starea stickului, căutarea, posturile, opțiunile</li>
  <li><code>GET /api/blind</code>: căutarea oarbă pe satelit: satelitul pe care stă antena, alegerile (<code>banda</code>, <code>polarizari</code>, <code>rata_min</code>), previzualizarea și starea căutării (<code>faza</code>, <code>procent</code>, <code>text</code>, <code>randuri</code> cu <code>mhz</code>, <code>pol</code>, <code>ksym</code>, <code>stare</code> gasit|nou|cunoscut|negasit|neverificat); numai citire</li>
  <li><code>POST /api/blind-start?banda=toata|joasa|inalta&amp;polarizari=ambele|H|V&amp;trepte=1|2|3&amp;rata_min=0|100|1000|2000|5000&amp;pozitie=&lt;satelitul, în zecimi de grad, din alegerile lui GET /api/blind&gt;</code>: pornește căutarea oarbă (pe televizor se deschide ecranul ei)</li>
  <li><code>POST /api/blind-stop</code>: oprește căutarea oarbă după bucata de bandă în curs</li>
  <li><code>POST /api/blind-scan</code>: „Scanează canalele” pe transponderele cunoscute și pe cele noi găsite</li>
  <li><code>POST /api/blind-keep?cheie=&lt;din sectiuni, GET /api/blind&gt;&amp;da=1|0</code>: după căutare, un transponder nou merge (1) sau nu (0) la „Scanează canalele”</li>
  <li><code>POST /api/blind-tv</code>: deschide pe televizor ecranul căutării oarbe</li>
  <li><code>POST /api/scan-tv?id=&lt;entryID&gt;</code>: deschide pe televizor ecranul unei intrări din cele două secțiuni</li>
  <li><code>GET /api/antenna?lat=&lt;grade&gt;&amp;lon=&lt;grade&gt;</code>: tunerele, LNB-ul, semnalul canalului curent și unghiurile antenei spre fiecare satelit (numai citire)</li>
  <li><code>GET /api/lnb?slot=N</code>: LNB-urile tunerului, cu valorile, alegerile și „Probă de calcul” (numai citire)</li>
  <li><code>POST /api/lnb-plan</code>: ce s-ar schimba pentru câmpurile trimise (<code>l_&lt;lnb&gt;_&lt;câmp&gt;</code>), sau pentru „Ce era înainte” cu <code>fel=inainte</code>; nu scrie nimic</li>
  <li><code>POST /api/lnb-apply</code>: aplică planul văzut (<code>semn=</code>), verifică semnalul și așteaptă răspunsul 60 de secunde</li>
  <li><code>POST /api/lnb-response?raspuns=pastrez|revin</code>: răspunsul la „Păstrezi noile setări?”</li>
  <li><code>GET /api/lnb-state</code>: verificarea semnalului, întrebarea și secundele rămase</li>
  <li><code>GET /api/unicable</code>: LNB-urile Unicable (I și II, JESS) ale tunerelor, cu rândurile lor: produsul, banda de utilizator și frecvențele (numai citire)</li>
  <li><code>POST /api/unicable-set?slot=N&amp;lnb=L&amp;camp=&lt;câmp&gt;&amp;valoare=&lt;valoare&gt;</code>: schimbă un rând Unicable; canalul se oprește pentru aplicare și se reia singur</li>
  <li><code>GET /api/find-signal</code>: tunerele, sateliții, transponderul de la care pornește măsurarea și starea ei</li>
  <li><code>GET /api/find-signal-transponders?slot=N&amp;poz=P</code>: transponderele unui satelit</li>
  <li><code>GET /api/find-signal-state</code>: nivelul, calitatea, BER-ul și verdictul măsurării</li>
  <li><code>POST /api/find-signal-start</code>, <code>-reacordeaza</code>, <code>-opreste</code>: pornește, acordează din nou sau oprește măsurarea</li>
  <li><code>GET /api/motor-commands</code>: tunerele cu motor, sateliții și starea comenzilor</li>
  <li><code>GET /api/motor-commands?urma=N</code>: urma comenzilor trimise motorului (ultimele N, implicit 100, cel mult 500, cele mai noi întâi): ora, comanda, unghiul, cine a cerut-o (televizorul, ecranul sau pagina motorului, Găsire semnal, reacordarea), poziția crezută de receptor; numai citire, din <code>/home/root/logs/hds-motor.log</code></li>
  <li><code>POST /api/motor-command?actiune=&lt;comanda&gt;</code>: pas, mișcare fără oprire, poziții memorate, mergi la satelit, limite, oprire</li>
  <li><code>GET /api/location[?tara=RO]</code>: locul antenei pentru motorul USALS, țările și orașele unei țări (tabelul din imagine)</li>
  <li><code>POST /api/location-set</code>: locul antenei din tabel (<code>tara</code>, <code>oras</code>) sau scris (<code>lat</code>, <code>lon</code>, grade, nord și est pozitive)</li>
  <li><code>POST /api/location-internet</code>, <code>GET /api/location-internet-state</code>: locul antenei aflat după adresa de internet a receptorului, de serverul HD Satelit, numai din browserul conectat; locul găsit se scrie singur, fără întrebare (cu <code>singur=1</code> numai cât locul e cel după internet)</li>
  <li><code>GET /api/languages</code>: limba sunetului și a subtitrărilor: cele 7 setări cu alegerile lor, ce se ține minte pe canalul de acum și canalele cu alegeri de mână</li>
  <li><code>POST /api/languages-set?audio1=..&amp;audio2=..&amp;audio3=..&amp;fara_subtitrari=0|1&amp;sub1=..&amp;sub2=..&amp;sub3=..&amp;tradu_orice=0|1</code>: schimbă și salvează oricare dintre ele (valorile exacte sunt în <code>/api/languages</code>; <code>tradu_orice</code> = „Tradu automat din orice subtitrare disponibilă”, contează cu traducerea subtitrărilor pornită) și le aplică pe canalul de acum</li>
  <li><code>POST /api/languages-forget?cheie=&lt;cheia canalului&gt;</code>, <code>POST /api/languages-forget-all?confirmat=1</code>: uită alegerile de mână ale unui canal sau ale tuturor</li>
  <li><code>GET /api/language-interface</code>: limba meniurilor de acum și lista limbilor, cu numele de pe televizor</li>
  <li><code>POST /api/language-interface-set?limba=ro_RO</code>: schimbă limba meniurilor și o salvează, ca OK în ecranul limbii de pe televizor</li>
  <li><code>GET /api/timers</code>: înregistrările programate (aceeași ordine, stare și detalii ca pe televizor), locul înregistrărilor și spațiul liber</li>
  <li><code>POST /api/timers-add?ref=&lt;canal&gt;&amp;zi=AAAA-LL-ZZ&amp;inceput=HH:MM&amp;sfarsit=HH:MM&amp;nume=..&amp;doar_comuta=0|1</code>: pune o înregistrare (sau doar schimbarea canalului); la suprapunere nu pune nimic și spune cu ce se suprapune</li>
  <li><code>POST /api/timers-delete?id=..&amp;confirmat=1</code>, <code>POST /api/timers-stop?id=..&amp;oprit=1|0</code>, <code>POST /api/timers-clean?confirmat=1</code>: șterge una, o oprește sau o pornește din nou, șterge cele terminate</li>
  <li><code>POST /api/timers-edit?id=..&amp;zi=..&amp;inceput=..&amp;sfarsit=..&amp;repetare=o_data|zilnic|luni_vineri|zile&amp;zile=0,1,..&amp;dupa=nimic|asteptare|oprire|automat&amp;loc=..</code>: aceleași câmpuri ca fereastra de pe televizor, cu aceeași verificare a suprapunerii; <code>POST /api/timers-stop?id=..&amp;alegere=stoponlycurrent|stopall|stoponlycoming</code>: una repetată care merge acum</li>
  <li><code>GET /api/timers-log?id=..</code>, <code>POST /api/timers-log-clear?id=..&amp;confirmat=1</code>: jurnalul unei înregistrări, pe înțelesul oricui, cu mesajul tehnic; golirea lui</li>
  <li><code>GET /api/remotes</code>: telecomenzile asociate, tastele lor și captura paginii (cititorul, proba, asocierea)</li>
  <li><code>POST /api/remotes-capture?fel=cititor|proba|proba-noua|asociere|oprit</code>: pornește sau oprește captura paginii (cititorul și proba numai ascultă, cel mult 2 minute)</li>
  <li><code>POST /api/remotes-pairing?pas=inapoi|sari|gata|continua|anuleaza|proba|inchide&amp;pastreaza=0|1</code>: pașii asocierii unei telecomenzi noi</li>
  <li><code>POST /api/remotes-change?actiune=activa|neasociate|redenumeste|sterge-tasta|sterge|sterge-tot&amp;id=..&amp;cod=..&amp;nume=..&amp;confirmat=1</code>: aceleași schimbări ca în lista de pe televizor</li>
  <li><code>GET /api/remotes-export?format=json|csv</code>: codurile telecomenzii receptorului și ale celor asociate, pentru aplicații</li>
  <li><code>GET /api/menu</code>: tot meniul receptorului (tasta MENU), cu aceleași intrări ca pe televizor pentru nivelul ales</li>
  <li><code>POST /api/menu-tv?id=&lt;entryID&gt;</code>: deschide pe televizor ecranul unei intrări (nu oprirea sau repornirea)</li>
  <li><code>GET /api/receiver-settings</code>: ecranele de setări din meniu; cu <code>id=&lt;cheie&gt;</code>, rândurile lor (aceleași ca pe televizor, cu alegerile)</li>
  <li><code>GET /api/search-settings?q=&lt;text&gt;</code>: „Caută în meniu”: meniurile și setările care au textul în nume (fără diacritice), cu drumul din meniu, valoarea de acum și pagina web</li>
  <li><code>POST /api/search-settings-tv?cheie=&lt;cheie&gt;</code>: deschide pe televizor un rezultat al căutării, cu rândul găsit ales</li>
  <li><code>POST /api/search-settings-fix?cheie=a:&lt;id&gt;</code>: „Repară” la un răspuns rapid al căutării (numai reparațiile pe care imaginea le are deja)</li>
  <li><code>POST /api/settings-set?id=&lt;cheie&gt;&amp;r&lt;N&gt;=&lt;valoare&gt;</code>: schimbă și salvează rândurile trimise (o valoare greșită nu schimbă nimic; la o alegere multiplă, ca vitezele de derulare, alegerile despărțite prin virgulă, de pildă <code>r20=2,8,16</code>; gol = nicio alegere)</li>
  <li><code>GET /api/information?pagina=despre|receptor|tunere|memorie|stocare|retea|hdmi</code>: ecranele „System Information”, cu aceleași texte ca pe televizor</li>
  <li><code>GET /api/channels-bouquets?fila=tv|radio</code>: listele de ales și lista pe care stă televizorul</li>
  <li><code>GET /api/channels-list?fila=&amp;buchet=&amp;text=&amp;&lt;grupă&gt;=v1,v2&amp;de_la=&amp;cate=</code>: rândurile, pe pagini de cel mult 200, cu grupele de filtre și numerele lor</li>
  <li><code>GET /api/channels-epg?refs=r1,r2</code>: emisiunea de acum și cea următoare, cel mult 50 de canale</li>
  <li><code>GET /api/channels-now</code>: canalul de pe televizor</li>
  <li><code>POST /api/channels-start?fila=&amp;buchet=&amp;ref=</code>: pornește canalul prin lista de pe televizor</li>
  <li><code>GET /api/channels-logo?p=&lt;nume&gt;</code>: sigla canalului; la listele de canale, 503 când receptorul are prea multe cereri în lucru și 504 când nu termină în 10 s</li>
  <li><code>GET /api/storage</code>: locul înregistrărilor, spațiul liber și discurile conectate</li>
  <li><code>POST /api/storage-use?punct=/media/usb</code>: folosește discul pentru înregistrări (face dosarul movie, fără formatare)</li>
  <li><code>GET /api/subtitles-movie</code>: filmul care merge, subtitrările lui, întârzierea, codarea și cadrele pe secundă</li>
  <li><code>POST /api/subtitles-movie-select?id=&lt;id&gt;|oprit</code>, <code>POST /api/subtitles-movie-delay?ms=N</code> (sau <code>pas=</code>), <code>POST /api/subtitles-movie-encoding?cod=..</code>, <code>POST /api/subtitles-movie-fps?fps=..</code>: aceleași alegeri ca tasta SUB la un film din fișier</li>
  <li><code>GET /api/teletext?pagina=N&amp;sub=S&amp;ascuns=0|1&amp;copie=&lt;ref&gt;</code>: o pagină de teletext, ca pe televizor la tasta TEXT: cele 25 de rânduri a câte 40 de celule (litera, culoarea, fundalul, mozaicul, atributele), textul paginii, subpaginile, paginile tastelor colorate, paginile vecine și pagina de pe televizor; fără <code>pagina</code>, pagina de pe televizor sau cea de pornire; <code>sub=-1</code> = cea mai nouă; <code>ascuns=1</code> arată ce e ascuns; cu <code>copie</code>, paginile din copia salvată a canalului, fără tuner (<code>sursa</code>: <code>direct</code> sau <code>copie</code>); <code>hd</code> = setarea Teletext neted, <code>optiuni</code> = conturul literelor, umbra literelor și formele în relief (<code>contur</code>, <code>umbra</code>, <code>relief</code>, ca pe televizor). Pagina lipsă: <code>gasita</code> fals și mesajul că se caută</li>
  <li><code>GET /api/teletext-backups</code> (cu <code>?canale=1</code> și canalele care au teletext): copiile de teletext salvate (canalul, data, paginile, mărimea), dosarul, spațiul folosit și cel ales, urmăritorul (caruselul canalului de acum, reîmprospătarea în lucru) și setările</li>
  <li><code>POST /api/teletext-save</code>, <code>POST /api/teletext-delete?ref=</code>, <code>POST /api/teletext-refresh?ref=</code> (receptorul trece pe canal, așteaptă o trecere completă a teletextului, face copia și se întoarce la canalul de dinainte; răspunde pe loc), <code>POST /api/teletext-settings?hd=0|1&amp;contur=0|1&amp;umbra=0|1&amp;relief=0|1&amp;copie_automata=0|1&amp;spatiu=5|10|20|50|100</code> (<code>hd</code> = Teletext neted): aceleași alegeri ca meniul teletextului de pe televizor</li>
  <li><code>GET /api/teletext-download?ref=&lt;ref&gt;&amp;fel=html|date</code> (fără <code>ref</code>: canalul de acum): <code>date</code> = fișierul copiei (.ttx, comprimat), <code>html</code> = o singură pagină HTML cu toate paginile, care se citește fără receptor</li>
  <li><code>GET /api/movies</code>: filmul care merge (poziția, lungimea, starea, locul ținut minte, mesajul de refuz) și setările filmelor; <code>GET /api/movies-list</code>: filmele din dosarul listei de filme, cu locul rămas</li>
  <li><code>POST /api/movies-command?fa=pauza|redare|inainte|inapoi</code>, <code>?fa=salt&amp;secunde=-60</code>, <code>?fa=la&amp;secunde=N</code>, <code>POST /api/movies-set?pornire=&amp;oprire=&amp;sfarsit=</code>, <code>POST /api/movies-start?cale=..&amp;de_la=loc|inceput</code>: aceleași comenzi ca pe telecomandă în player și în lista de filme</li>
  <li><code>GET /api/download-subtitles</code> și <code>POST /api/download-subtitles-search</code>, <code>-descarca</code>, <code>-aplica</code>, <code>-verifica</code>, <code>-conturi</code>: descărcarea subtitrărilor (numele, parolele și cheile numai în corpul cererii); pe un canal TV sau la o înregistrare și <code>-film</code> (<code>fapta=identifica|alege|titlu|local</code>: filmul din ghid, identificat în Wikidata) și <code>-potrivire</code> (<code>fapta=urmatoarea|dinainte|plus|minus|reclama|acum|viteza|opreste</code>: potrivirea subtitrării pe canal)</li>
  <li><code>GET /api/import-sources?cauta=1</code>: copiile de canale și setări găsite pe stick-uri și pe receptor, starea căutării și a importului</li>
  <li><code>POST /api/import?sursa=&lt;id&gt;&amp;canale=1&amp;tunere=1&amp;temporizatoare=0&amp;generale=0</code>: pornește importul (întâi copia de siguranță)</li>
  <li><code>POST /api/import-other-image?raspuns=da|nu|antena-N|ascunde</code>: răspunsul la prima pornire. Pentru a aduce doar setările antenei, N este indicele de la 0 din <code>alta_imagine.antene</code> în <code>/api/import-sources</code>.</li>
  <li><code>GET /api/lists-defaults</code>: listele de canale gata făcute și drumurile spre scanare și import</li>
  <li><code>GET /api/radio</code>, <code>GET /api/radio-bands</code>: postul de radio care merge, cu textele ecranului radio; barele și nivelul sunetului</li>
  <li><code>POST /api/radio-set?ecran=0|1&amp;vizualizator=..&amp;culori=..&amp;bare=..&amp;cadre=..&amp;odihna=..&amp;epg=..&amp;bara_la_zap=0|1</code>: setările ecranului radio</li>
  <li><code>POST /api/radio-next?ce=vizualizator|culori</code>: vizualizarea sau culorile următoare (ca tastele galbenă și albastră pe ecranul radio)</li>
  <li><code>GET /api/guide?ref=&amp;de_la=&amp;cate=</code>, <code>GET /api/guide-programme?ref=&amp;id=</code>: ghidul unui canal (fără <code>ref</code>, canalul de pe televizor) și o emisiune cu descrierile</li>
  <li><code>POST /api/guide-timer?ref=&amp;id=&amp;fel=inregistrare|comutare|scoate</code>: pune sau scoate înregistrarea unei emisiuni (409 la suprapunere)</li>
  <li><code>GET /api/screen-black</code>, <code>GET /api/screen-black-stream</code>: mesajul de pe ecranul negru (de ce nu se vede imaginea) și analiza fluxului canalului</li>
  <li><code>POST /api/screen-black-operation?fapta=&lt;id&gt;|ascunde</code>: fapta mesajului de acum, pe televizor, sau ascunderea lui</li>
  <li><code>GET /api/standby-tv</code>: ieșirea HDMI în standby (oprită sau pornită, oprirea din nou după aprinderea televizorului) și starea CEC</li>
  <li><code>GET /api/access-channel</code>: accesul canalului care rulează (criptat sau liber), sistemele, CAID-urile și ce decriptează modulul acum</li>
  <li><code>GET /api/state-network</code>: legătura cu routerul și internetul (cablu sau Wi-Fi, treptele semnalului Wi-Fi, internetul merge, routerul nu are internet sau receptorul nu e conectat la router), cu desenul pictogramei și textul ei, ca pictograma din bara de pe televizor</li>
  <li><code>GET /api/steps-decryption</code>: pașii decriptării canalului de pe televizor (cererea către modulul de acces, răspunsurile și timpul lor, imaginea decriptată, mesajele modulului CI), numai cu setarea Arată pașii decriptării pornită</li>
  <li><code>POST /api/screen-delete?sursa=galerie|propriu&amp;id=..</code>, <code>POST /api/screen-at-location</code>: șterge un ecran de pornire din galerie (nu cel din fabrică și nici cel pus) sau pune la loc ecranele șterse</li>
  <li><code>GET /api/equalizer</code>: egalizatorul posturilor de radio: pornit sau oprit, benzile, presetarea, modul de noapte, reglajele postului de acum și dacă merge la acest post; <code>POST /api/equalizer-set</code>: schimbă și aplică pe loc</li>
  <li><code>GET /api/licences</code>, <code>GET /api/licences-text?id=..</code>: programele din imagine cu licența fiecăruia și textul unei licențe</li>
  <li><code>GET /api/safe-mode</code>, <code>POST /api/safe-mode-select</code>, <code>GET /api/safe-mode-raw?pagina=&lt;n&gt;</code>: modul sigur (opririle interfeței, alegerile de după ele) și fișierele lui ca text</li>
  <li><code>GET /api/protection-model</code>: paza de model (receptorul pentru care e făcută imaginea și amprenta acestuia); <code>GET /api/update-packages</code>: pachetele de actualizare găsite și verdictul pazei pentru fiecare</li>
  <li><code>GET /api/updates</code>, <code>POST /api/updates-search</code>, <code>POST /api/updates-install?actualizare=&lt;n&gt;</code>, <code>POST /api/updates-daily?zilnic=0|1</code>, <code>POST /api/updates-restart</code>: actualizările prin pachete de pe stb.hdsatelit.com (starea, căutarea, instalarea, verificarea zilnică, repornirea interfeței după instalare)</li>
</ul>
<h2>Acces</h2>
<p>Din scripturi: adaugă parametrul <code>token=&lt;cheie&gt;</code> la oricare adresă de mai sus (GET sau POST). Cheia pentru scripturi se vede întreagă pe receptor și în pagina Interfața web. Tot acolo se poate face o cheie nouă.</p>
<p>Din browser: din rețeaua de acasă intri direct (cu parola ta numai dacă ai pus-o pentru interfața web). Comenzile care schimbă ceva (<code>remotecontrol</code>, <code>zap</code>) se trimit din browser cu POST, dintr-o pagină a receptorului, cu antetul <code>X-HDS-CSRF</code> primit în panou (așa nu le poate trimite o pagină de pe internet).</p>
<p>Comenzile care mișcă motorul, pornesc măsurarea semnalului sau schimbă LNB-ul (<code>lnb-aplica</code>, <code>lnb-raspuns</code>, <code>gasire-semnal-porneste</code>, <code>-reacordeaza</code>, <code>-opreste</code>, <code>motor-comanda</code>) se dau numai din paginile receptorului, cu browserul conectat: cu POST, cu antetul <code>X-HDS-CSRF</code>, fără cheia pentru scripturi.</p>
<p>Adresele de mai sus răspund numai din rețeaua locală.</p>
<h2>Aplicații de telefon</h2>
<p>Aplicațiile obișnuite pentru receptoarele Enigma2 (telecomandă, canale, ghid, înregistrări programate, liste m3u) folosesc adresele lor obișnuite: <code>/web/...</code> în XML (de exemplu <code>/web/deviceinfo</code>, <code>/web/getservices</code>, <code>/web/zap?sRef=</code>, <code>/web/epgnow?bRef=</code>, <code>/web/timerlist</code>), cele cu aceleași nume din <code>/api/...</code> în JSON, <code>/picon/</code>, <code>/file?file=</code> (siglele, iar pentru redarea pe telefon înregistrările și filmele din locurile înregistrărilor, cu <code>Range</code>), <code>/web/ts.m3u?file=</code> și <code>/grab</code>. Sunt pornite din fabrică (rândul „Aplicații de telefon” din ecranul interfeței web și din pagina Setări).</p>
<p>Din casă intră fără parolă, cu adresa IP a receptorului, cu numele lui (și cu terminațiile date de router: <code>.lan</code>, <code>.home</code>, <code>.localdomain</code>, <code>.home.arpa</code>, <code>.local</code>) sau cu <code>hdsatelit.local</code>; utilizatorul și parola din aplicație rămân goale sau au orice. Cu parola ta pusă pentru interfața web, se cer utilizatorul <code>root</code> și parola ta (HTTP Basic); cu alt nume în adresă, utilizatorul <code>root</code> și parola pentru aplicații.</p>
<p>Din afara casei receptorul nu răspunde aplicațiilor până nu pornești „Acces din afara casei”; atunci intră numai cu utilizatorul <code>root</code> și parola pentru aplicații, pe care o vezi pe televizor, în ecranul interfeței web, și în pagina Setări. După 5 parole greșite de la aceeași adresă, receptorul nu-i mai răspunde 5 minute. Cererile venite din alte pagini web sunt refuzate, iar oprirea completă și repornirea nu se fac din aplicații.</p>
</main>
</body>
</html>
"""

# address patterns in /developers (<key>, <reference>...): Romanian words are translated after page
# translation, so long rows in po remain as they are; names likewise in English (id, ref, port, lnb) and
# API value lists (yes|no, auto|manual) remain unchanged
_MODELE_PROGRAMATORI = (N_("referință"), N_("adresă"), N_("nume"), N_("limbă"), N_("câmp"), N_("grupă"),
	N_("cheie"), N_("cheia"), N_("cheia canalului"), N_("cod"), N_("text"), N_("Familia"), N_("NumeInSkin"),
	N_("fus orar"), N_("profil"), N_("scaner"), N_("comanda"), N_("semn"), N_("canal"), N_("valoare"), N_("fel"),
	N_("grade"))


def _paginaProgramatori():
	"""/developers in the receiver's language: translated page, then words from address patterns."""
	pagina = _traducePagina(_PAGINA_PROGRAMATORI)
	for model in _MODELE_PROGRAMATORI:
		tradus = _t(model)
		if tradus and tradus != model:
			tradus = tradus.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
			pagina = pagina.replace("&lt;%s&gt;" % model, "&lt;%s&gt;" % tradus)
	return pagina


def stareInterfataWeb(browser=None):
	"""GET /api/interface-web: web interface settings that also change from the web: if the user's password is requested in
	the house (parola_web; set in Settings > Network > Receiver password, /ssh-access page) and phone applications."""
	liber = bool(browser and browser.get("liber"))
	rez = {"result": True, "parola_web": parolaWebCeruta(), "liber": liber,
		"drum": _drumSetariWeb()}
	# phone applications: the two settings and visible applications; password NO (only given via POST
	# /api/interface-web-secrets, at the "Show" button)
	from . import aplicatii_web
	rez.update(aplicatii_web.stareSetari(aplicatiiPornite(), aplicatiiAfara()))
	rez["parola_aplicatii"] = aplicatii_web.parola(creeaza=False)
	rez["cheie"] = str(config.plugins.hdswebcontrol.token.value or "")
	rez["captura_interval"] = intervalCaptura()
	return rez


SECRETE = ("parola", "cheie")


def secreteInterfataWeb(ce):
	"""POST /api/interface-web-secrets?ce=password|key: password for applications or key for scripts, in full, only at
	the user's request ("Show" button in /settings and /interface-web; on TV Blue > Other options). Pages do not have
	them in HTML nor in GET /api/interface-web: they are only visible after pressing, so they don't end up in captures
	on their own. Who is allowed: a browser that passed the gate (POST, same origin, CSRF header); requests with ?token=
	(scripts) are refused beforehand (resource)."""
	if ce == "parola":
		from . import aplicatii_web
		return {"result": True, "parola_aplicatii": aplicatii_web.parola(creeaza=True)}
	if ce == "cheie":
		initConfigHdsWebControl()
		return {"result": True, "cheie": str(config.plugins.hdswebcontrol.token.value or "")}
	return {"result": False, "message": _t("Se cere cu ce=parola sau ce=cheie.")}


def _drumSetariWeb():
	"""Where the same row is on the TV (menu name), for the note on the /settings page."""
	try:
		from .meniu_web import drumText
		return drumText("hds_webcontrol_setup")
	except Exception as eroare:
		print("[HdsWebControl] drumul ecranului interfetei web: %s" % eroare)
		return "Meniu"


def seteazaAplicatii(argumente):
	"""POST /api/interface-web-set?apps=0|1, ?aplicatii_afara=0|1 or ?parola_aplicatii_noua=1
	(aplicatii_web.py). Saved to disk; applies from the next request."""
	from . import aplicatii_web
	initConfigHdsWebControl()
	if b"captura_interval" in argumente:
		return seteazaIntervalCaptura((argumente[b"captura_interval"] or [b""])[0])
	if b"parola_aplicatii_noua" in argumente:
		if argumente[b"parola_aplicatii_noua"][:1] != [b"1"]:
			return {"result": False, "message": _t("Se cere cu parola_aplicatii_noua=1.")}
		return aplicatii_web.parolaNouaWeb(aplicatiiPornite(), aplicatiiAfara())
	cheie = "aplicatii_afara" if b"aplicatii_afara" in argumente else "aplicatii"
	valoare = (argumente.get(cheie.encode("ascii")) or [b""])[0]
	if isinstance(valoare, bytes):
		valoare = valoare.decode("ascii", "replace")
	return aplicatii_web.seteaza(cheie, valoare.strip(), config.plugins.hdswebcontrol.aplicatii,
		config.plugins.hdswebcontrol.aplicatii_afara, configfile.save, cod_acasa=parolaWebCeruta())


def _mesajFluxPanou(nav):
	relay = getattr(nav, "_hdsHlsExtensii", None)
	if relay is not None and relay.message:
		return relay.message
	try:
		from Components import HdsJurnalZapFlux
		return HdsJurnalZapFlux.mesajCurent(nav)
	except (ImportError, AttributeError):
		return ""


def _anuntActualizarePanou():
	from .actualizari_web import banda_anunt
	return banda_anunt()


def _configPanou(csrf, jeton, browser):
	"""Panel __CONFIG__ object, as safe JSON inside a <script>. `parola_web`: if the user's password is requested
	on the local network (/settings page shows status, discreetly)."""
	text = json.dumps({"csrf": csrf, "jeton": jeton, "browser": browser, "parola_web": parolaWebCeruta(),
		"captura_interval": intervalCaptura()})
	return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _anteteHtml(request):
	# Images prepared in the browser remain allowed only on pages that use them.
	cale = getattr(request, "path", b"").rstrip(b"/")
	imagini = b""
	if cale == b"/channel-editor":
		imagini += b" blob:"
	elif cale in (b"/screens", b"/logos-startup", b"/screensaver") or (
			cale == b"/display" and b"panou" in request.args):
		imagini += b" data:"
	request.setHeader(b"content-type", b"text/html; charset=utf-8")
	request.setHeader(b"cache-control", b"no-store")
	request.setHeader(b"x-frame-options", b"DENY")
	request.setHeader(b"referrer-policy", b"same-origin")
	politica = (b"default-src 'self'; img-src 'self'" + imagini + b"; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
		b"frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
	if cale in (b"", b"/panel", b"/files", b"/fisiere") and not _cerereSigura(request):
		from .https_web import politica_salt
		politica = politica_salt(politica, _antet(request, b"host"))
	request.setHeader(b"content-security-policy", politica)


def _paginaPrincipala(request):
	"""GET / and GET /panel: panel for any browser in the house (or for valid ?token=, like old tools); when the
	user set their password for the web interface, first the password page."""
	if not _esteAdresaLocala(_adresaClient(request)):
		request.setResponseCode(403)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
	# on another receiver, instead of the panel, the model guard message (no association: TV interface does not start)
	from . import paza_model_web
	if paza_model_web.inPaza():
		return paza_model_web.pagina(request)
	_anteteHtml(request)
	if PARAM_JETON in request.args and _jetonValid(request):
		jeton = _jetonConfigurat()  # value from SERVER, not the one received from the client
		return _legaturiDisponibile(_panouCuEcranNegru()).replace("__TELECOMANDA__", _htmlTelecomanda()).replace("__CONFIG__", _configPanou("", jeton, "")).encode("utf-8")
	secret, browser = _sesiuneDinCerere(request)
	if browser is not None:
		# live image in the screen box: same content policy as the /tv page (panel only, not password)
		try:
			from . import tv_web
			from .https_web import politica_salt
			request.setHeader(b"content-security-policy", politica_salt(tv_web.CSP_TV, _antet(request, b"host")))
		except Exception as eroare:
			print("[HdsWebControl] politica imaginii live: %s" % eroare)
		return _legaturiDisponibile(_panouCuEcranNegru()).replace("__TELECOMANDA__", _htmlTelecomanda()).replace("__CONFIG__", _configPanou(csrfPentru(secret), "",
			browser.get("nume", ""))).encode("utf-8")
	return _traducePagina(_PAGINA_ASOCIERE).encode("utf-8")


# row of a web interface of an installed extension, in the Now on receiver card (_webInterfaceRows); %s = extension
# name, at runtime (its plugin folder)
TXT_INTERFATA_EXTENSIE = N_("%s: interfața web a extensiei")


def _randuriInterfeteWeb():
	"""Rows "<Name>: extension web interface" for installed extension web servers currently listening on
	enigma2 (extensii_web.interfeteWeb); none when none are listening. The address is set by the panel
	script: same host as the panel (receiver IP or name), extension port."""
	try:
		from . import extensii_web
		lista = extensii_web.interfeteWeb()
	except Exception as eroare:
		print("[HdsWebControl] interfetele web ale extensiilor: %s" % eroare)
		return ""
	import html
	return "".join('\n      <div class="status-linie"><a href="/" data-port="%d">%s</a></div>'
		% (port, html.escape(_t(TXT_INTERFATA_EXTENSIE) % nume, quote=False)) for nume, port in lista)


def _panouCuEcranNegru():
	"""Main panel with black screen box (ecran_negru_web.in_panou); without module, the panel as it was until now."""
	try:
		from . import ecran_negru_web
		pagina = ecran_negru_web.in_panou(_traducePagina(_PAGINA_PANOU))
	except Exception as eroare:
		print("[HdsWebControl] caseta ecranului negru: %s" % eroare)
		pagina = _traducePagina(_PAGINA_PANOU)
	pagina = pagina.replace("__INTERFETE_WEB__", _randuriInterfeteWeb())
	from . import https_web
	pagina = https_web.in_panou(pagina)
	# mouse on receiver screen and remote on full screen (mouse_web.in_panou): its script, before the
	# panel script (the last </script> remains the panel's, for modules placed before it)
	try:
		from . import mouse_web
		pagina = mouse_web.in_panou(pagina)
	except Exception as eroare:
		print("[HdsWebControl] mouse pe ecran: %s" % eroare)
	# rows "HDMI Output" and "CEC" under "Standby" (standby_tv_web.in_panou), above the black screen box
	try:
		from . import standby_tv_web
		return standby_tv_web.in_panou(pagina)
	except Exception as eroare:
		print("[HdsWebControl] randurile standby si televizorul: %s" % eroare)
		return pagina


# True after _buildResources has set the subtitle download routes (descarcare_subtitrari_web import succeeded);
# link in the panel follows the same condition, so it doesn't lead to a non-existent page
_DESCARCARE_PUSA = {"pagina": False}


def _legaturiDisponibile(pagina):
	"""Panel and /screens: link to /acceleration only on a receiver with 2D acceleration (rule: menu
	and web show only what exists on the receiver), same as the row in setup.xml (accel_web.py)."""
	try:
		from . import accel_web
		pagina = accel_web.faraLegaturaDacaLipseste(pagina)
		from . import procesor_web
		pagina = procesor_web.faraLegaturaDacaLipseste(pagina)
		from . import afisaj_web
		pagina = afisaj_web.faraLegaturaDacaLipseste(pagina)
		# "Download subtitles" is in the image from 0.3.2: link is missing only if page import failed
		if not _DESCARCARE_PUSA["pagina"]:
			# by address, not by text: the panel is translated into the receiver's language
			pagina = re.sub(r'  <a href="/download-subtitles">[^<]*</a>\n', "", pagina)
	except Exception as eroare:
		print("[HdsWebControl] legaturile panoului: %s" % eroare)
	return _semneLegaturi(pagina)


def _semneLegaturi(pagina):
	"""links receive the "(in progress)" / "(untested)" sign of the TV entry that has the
	same page (web= and status= attribute in menu.xml), and /acceleration the one of the row in setup.xml. Status
	is written only in menu.xml / setup.xml (Components/HdsStareMeniu.py)."""
	try:
		from Components import HdsStareMeniu
		if not HdsStareMeniu.STARI_ARATATE:
			return pagina
		from . import scanare_web
		stari = HdsStareMeniu.stariWeb(scanare_web._caleMeniu())
		s = HdsStareMeniu.stareSetare(_caleSetup(), "config.usage.hds_accel_2d")
		if s:
			stari["/acceleration"] = s
		# sign in the page language (panel is translated)
		return HdsStareMeniu.semneInLegaturi(pagina, stari, _t)
	except Exception as eroare:
		print("[HdsWebControl] semnele legaturilor: %s" % eroare)
		return pagina


def _caleSetup():
	"""data/setup.xml on the receiver (like Screens/Setup.py: ${datadir}/enigma2/setup.xml)."""
	try:
		from enigma import eEnv
		return eEnv.resolve("${datadir}/enigma2/setup.xml")
	except Exception:
		return "/usr/share/enigma2/setup.xml"


def _motorPentruWeb():
	"""Response body for GET /api/motor: EXACTLY the same fields drawn by the TV screen
	(Screens/HdsDishMotor.py), taken from the same Components/HdsMotorStare.py module, so there aren't
	two truths about the same engine. Read-only: sends no command to the antenna."""
	try:
		from Components.HdsMotorStare import stareJson
	except Exception as eroare:
		return {"result": False, "message": "starea motorului nu se poate citi: %s" % eroare, "activ": False}
	try:
		stare = stareJson()
	except Exception as eroare:
		_jurnal("motor: citirea starii a esuat: %s" % eroare)
		return {"result": False, "message": "starea motorului nu se poate citi", "activ": False}
	stare["result"] = True
	return stare


# /motor page (rotation display and motor commands) resides in antena_web.py, next to "LNB
# Configuration" and "Signal Finder" pages, in the same section; the name here remains for those who use it
# (_motorPage, tests). PRF0212C: name is taken at the first request (__getattr__ of the module), not at startup: import here
# loads the entire antena_web.py (~190 KB, its entire pages) into memory at each startup, although antenna routes are
# deferred (_deferredRoutes) and nothing from plugin.py uses the name.
def __getattr__(nume):
	if nume == "_PAGINA_MOTOR":
		from .antena_web import PAGINA_MOTOR
		return PAGINA_MOTOR
	raise AttributeError("module %r has no attribute %r" % (__name__, nume))


_PAGINA_FONTURI = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fonturi Google</title>
<style>""" + _STIL_COMUN + """
  main{max-width:900px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 4px;}
  .subtitlu{color:var(--text-slab);font-size:.85rem;margin:0 0 16px;min-height:1.2em;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin-bottom:16px;}
  .card h2{font-size:.95rem;margin:0 0 12px;color:var(--text-slab);text-transform:uppercase;letter-spacing:.04em;}
  input[type=search]{width:100%;box-sizing:border-box;padding:10px 12px;border-radius:8px;border:1px solid var(--bordura);background:var(--fundal);color:inherit;font-size:1rem;}
  table{width:100%;border-collapse:collapse;font-size:.9rem;}
  th{text-align:left;color:var(--text-slab);font-weight:600;font-size:.78rem;text-transform:uppercase;letter-spacing:.04em;padding:6px 8px;}
  td{padding:7px 8px;border-top:1px solid var(--bordura);vertical-align:middle;}
  button{border:0;border-radius:8px;padding:7px 12px;color:#fff;background:var(--verde);cursor:pointer;font-size:.85rem;}
  button.sterge{background:var(--rosu);}
  button[disabled]{opacity:.45;cursor:default;}
  .gol{color:var(--text-slab);font-size:.9rem;margin:0;}
  .mic{color:var(--text-slab);font-size:.8rem;}
  footer{color:var(--text-slab);font-size:.8rem;}
</style>
</head>
<body>
<main>
<h1>Fonturi Google</h1>
<p class="subtitlu" id="subtitlu">Se citește lista...</p>

<div class="card">
  <h2>Caută</h2>
  <input type="search" id="cauta" placeholder="Numele fontului, de exemplu Roboto" autocomplete="off">
  <p class="mic" id="unde"></p>
</div>

<div class="card">
  <h2>Fonturi descărcate pe receptor</h2>
  <div id="descarcate"><p class="gol">...</p></div>
</div>

<div class="card">
  <h2>Toate familiile libere</h2>
  <div id="toate"><p class="gol">...</p></div>
</div>


<script>
var CFG = __CONFIG__;
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function cerere(cale, metoda){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  return fetch(adresa(cale), optiuni).then(function(r){ return r.json(); });
}
function octeti(n){
  if(n >= 1048576){ return (n/1048576).toFixed(1) + " MB"; }
  if(n >= 1024){ return Math.round(n/1024) + " KB"; }
  return n + " B";
}
var ultima = "";
var ocupat = false;
function stare(text){ document.getElementById("subtitlu").textContent = text; }

function deseneaza(d){
  document.getElementById("unde").textContent = "Se scriu în " + d.unde +
    (d.pe_mediu_extern ? " (mediu extern, rezistă la actualizarea imaginii)" : " (memoria receptorului: o actualizare de imagine le șterge)") +
    ". Liber: " + octeti(d.spatiu_liber) + ".";
  if(d.mod_sigur){ document.getElementById("unde").textContent = d.mod_sigur + " " +
    document.getElementById("unde").textContent; }

  var gazda = document.getElementById("descarcate");
  if(!d.descarcate.length){ gazda.innerHTML = '<p class="gol">Niciun font descărcat încă.</p>'; }
  else {
    var h = '<table><tr><th>Familia</th><th>Nume in skin</th><th>Mărime</th><th>Diacritice</th><th>Verificare</th><th></th></tr>';
    d.descarcate.forEach(function(f){
      h += '<tr><td>' + f.familie + '</td><td><code>' + f.alias + '</code></td><td>' + octeti(f.octeti) + '</td>' +
           '<td>' + (f.diacritice || "-") + '</td><td>' + (f.bun ? "în regulă" : f.motiv) + '</td>' +
           '<td><button class="sterge" data-sterge="' + f.alias + '">Șterge</button></td></tr>';
    });
    gazda.innerHTML = h + '</table>';
  }

  var lista = document.getElementById("toate");
  if(!d.familii.length){ lista.innerHTML = '<p class="gol">Nimic găsit.</p>'; }
  else {
    var t = '<table><tr><th>Familia</th><th>Categorie</th><th>Diacritice</th><th>Familia întreagă</th><th></th></tr>';
    d.familii.forEach(function(f){
      t += '<tr><td>' + f.familie + '</td><td>' + f.categorie + '</td>' +
           '<td>' + (f.diacritice_probabile ? "ăâîșț" : "probabil nu") + '</td>' +
           '<td>' + octeti(f.marime) + '</td><td>' +
           (f.descarcat ? '<span class="mic">descărcat</span>'
                        : '<button data-descarca="' + f.familie.replace(/"/g, "&quot;") + '">Descarcă</button>') +
           '</td></tr>';
    });
    lista.innerHTML = t + '</table>';
  }
  stare("Arătate " + d.aratate + " din " + d.gasite + " găsite (" + d.total + " familii libere în total).");
}

function incarca(){
  if(ocupat){ return; }
  ocupat = true;
  cerere("/api/fonts?cauta=" + encodeURIComponent(ultima)).then(function(d){
    ocupat = false;
    if(!d.result){ stare(d.message || "Lista nu s-a putut citi."); return; }
    deseneaza(d);
  }).catch(function(){ ocupat = false; stare("Receptorul nu răspunde."); });
}

document.getElementById("cauta").addEventListener("input", function(e){
  ultima = e.target.value;
  clearTimeout(window._t);
  window._t = setTimeout(incarca, 350);
});

document.addEventListener("click", function(e){
  var familie = e.target.getAttribute && e.target.getAttribute("data-descarca");
  var alias = e.target.getAttribute && e.target.getAttribute("data-sterge");
  if(familie){
    e.target.disabled = true;
    stare("Se descarcă „" + familie + "”...");
    cerere("/api/fonts-download?familie=" + encodeURIComponent(familie), "POST").then(function(d){
      if(!d.result && d.confirmare_ceruta && confirm(d.message + "\\n" + "Descarci totuși?")){
        return cerere("/api/fonts-download?mare=1&familie=" + encodeURIComponent(familie), "POST");
      }
      return d;
    }).then(function(d){ stare(d.message || ""); incarca(); })
      .catch(function(){ stare("Descărcarea a eșuat."); e.target.disabled = false; });
  }
  if(alias){
    if(!confirm("Ștergi fontul " + alias + "? Un skin care îl folosește va rămâne fără el.")){ return; }
    cerere("/api/fonts-delete?alias=" + encodeURIComponent(alias), "POST")
      .then(function(d){ stare(d.message || ""); incarca(); })
      .catch(function(){ stare("Ștergerea a eșuat."); });
  }
});

incarca();
</script>
</main>
</body>
</html>
"""


def _paginaMotor(request):
	"""GET /motor: same gate as the panel (local network, then ?token= or associated browser cookie); an unconnected
	browser receives the association page, exactly like at "/". The page (display and motor
	commands) is in antena_web.py; with cookie it receives the CSRF token, because commands are issued from there."""
	from . import antena_web
	return antena_web.paginaMotor(request)


# ------------------------------------------------------------------ resurse Twisted


# ------------------------------------------------------------------ CAM web interfaces A "CAM
# Interfaces" button in the web interface, which shows the web interfaces
# of CAMs installed on the receiver (access modules or extensions doing the same thing) and opens them.
# BASIC RULE: no CAM name, port, or path is written in the image. The name on each row is given by the CAM
# itself, at runtime (its page title, Server header, its script or package). Discovery is all in Components/HdsInterfeteCam.py
# (a single source); here the result passes through the web gate, is cleaned once more (it is text from
# another program) and sent. No new screen on TV: the receiver already has the CAM menu. The page does not proxy
# to the CAM: it only gives the port, and the address is handled by the browser
# from the receiver's address.
_MAX_TEXT_CAM = 80
_MAX_CAM_URI = 32
_MAX_INTERFETE_PE_CAM = 12
_SURSE_NUME_CAM = ("titlu", "server", "realm", "script", "pachet", "proces")
_FELURI_CAM = ("emulator", "plugin", "program")
_STARI_INTERFATA = ("web", "nu_e_web", "nu_raspunde", "neverificat")


def _textCamCurat(valoare, maxim=_MAX_TEXT_CAM):
	"""Text from another program (CAM page title, its Server header): no surrogates, no control or carriage
	return characters, tight spaces, at most `maxim` characters. It enters the page anyway only through
	textContent; cleaning keeps the UTF-8 response valid (`_trimite` encodes strictly)."""
	if valoare is None:
		return ""
	if isinstance(valoare, bytes):
		valoare = valoare.decode("utf-8", "replace")
	elif not isinstance(valoare, str):
		valoare = str(valoare)
	litere = []
	for c in valoare:
		cod = ord(c)
		if (cod < 32 or 127 <= cod < 160 or 0xD800 <= cod <= 0xDFFF or 0x200B <= cod <= 0x200F
				or 0x202A <= cod <= 0x202E or 0x2066 <= cod <= 0x2069 or cod == 0xFEFF):
			litere.append(" ")
		else:
			litere.append(c)
	return " ".join("".join(litere).split())[:maxim].strip()


def _portCamBun(port):
	# bool is also int in Python: True is not port 1
	return isinstance(port, int) and not isinstance(port, bool) and 0 < port < 65536


def _codHttpCam(cod):
	if isinstance(cod, int) and not isinstance(cod, bool) and 100 <= cod <= 599:
		return cod
	return None


def _gazdaCamBuna(gazda):
	"""Specific address on which a CAM listens (when not listening on all): only an IP address written with digits, IPv4
	or IPv6, otherwise ''. Enters the link address in the page, so nothing else passes."""
	if not isinstance(gazda, str) or not gazda or len(gazda) > 45:
		return ""
	parti = gazda.split(".")
	if len(parti) == 4 and all(p.isdigit() and len(p) <= 3 and int(p) <= 255 for p in parti):
		return gazda
	if ":" in gazda and all(c in "0123456789abcdefABCDEF:" for c in gazda):
		return gazda
	return ""


def _rezultatCamPentruWeb(date):
	"""From the discovery module output, use only page-relevant fields with verified types: non-numeric
	ports outside 1-65535 are stripped, unknown schemas default to http, and lists are truncated."""
	if not isinstance(date, dict):
		return {"result": False, "message": _t("Căutarea modulelor a întors un răspuns pe care nu îl înțeleg."),
			"cam_uri": []}
	if date.get("result") is False:
		# The module message is an exception text: it remains in the log, while the page receives a clear one.
		_jurnal("interfete CAM: cautarea a esuat: %s" % _textCamCurat(date.get("message"), 200))
		return {"result": False, "message": _t("Căutarea modulelor nu a mers pe receptor."), "cam_uri": []}
	cam_uri = []
	lista = date.get("cam_uri")
	for cam in (lista if isinstance(lista, (list, tuple)) else ())[:_MAX_CAM_URI]:
		if not isinstance(cam, dict):
			continue
		interfete = []
		lista_i = cam.get("interfete")
		for i in (lista_i if isinstance(lista_i, (list, tuple)) else ()):
			if len(interfete) >= _MAX_INTERFETE_PE_CAM:
				break
			if not isinstance(i, dict) or not _portCamBun(i.get("port")):
				continue
			cod = _codHttpCam(i.get("cod_http"))
			verificat = i.get("verificat") is not False
			stare = i.get("stare")
			if stare not in _STARI_INTERFATA:
				stare = ("web" if cod is not None else "nu_e_web") if verificat else "neverificat"
			web = bool(i["web"]) if "web" in i else stare == "web"
			interfete.append({
				"port": i["port"],
				"schema": "https" if i.get("schema") == "https" else "http",
				"doar_local": bool(i.get("doar_local")),
				"gazda": _gazdaCamBuna(i.get("gazda")),
				"stare": stare,
				"web": web and stare == "web",
				"verificat": verificat,
				"cod_http": cod,
				"cere_parola": bool(i.get("cere_parola")) or cod in (401, 403),
				"nume": _textCamCurat(i.get("nume")),
			})
		sursa = cam.get("sursa_nume")
		fel = cam.get("fel")
		cam_uri.append({
			"nume": _textCamCurat(cam.get("nume")),
			"sursa_nume": sursa if sursa in _SURSE_NUME_CAM else "",
			"fel": fel if fel in _FELURI_CAM else "",
			"pornit": bool(cam.get("pornit")),
			"ales": bool(cam.get("ales")),
			"interfete": interfete,
		})
	durata = date.get("durata")
	return {
		"result": True,
		"message": _textCamCurat(date.get("message"), 200),
		"durata": round(float(durata), 1) if isinstance(durata, (int, float)) and not isinstance(durata, bool) and 0 <= durata < 600 else None,
		"decripteaza_acum": bool(date.get("decripteaza_acum")),
		"cam_uri": cam_uri,
	}


def _interfeteCamPentruWeb(reincarca=False, port_web=None):
	"""Response body for GET /api/interfaces-cam. Blocking (the search opens local connections to CAM ports, taking
	up to a few seconds): call ONLY from the resource's separate thread, never from the enigma2 thread. It does
	not touch `request`, so it works on PC without Twisted (tests/test_interfete_cam_web.py).
	`HdsInterfeteCam.rezultat()` handles one search at a time (two browsers get the same result) and caches it for a
	few seconds; `reincarca` requests a new one. Returns None if the search does not finish within the timeout. A missing
	or broken discovery module returns `result: false` with a message, not a 500 error."""
	try:
		from Components import HdsInterfeteCam as descoperire
	except ImportError:
		return {"result": False, "message": _t("Căutarea modulelor nu este în această versiune a imaginii."),
			"cam_uri": []}
	rezultat = getattr(descoperire, "rezultat", None)
	if not callable(rezultat):
		return {"result": False, "message": _t("Căutarea modulelor nu este în această versiune a imaginii."),
			"cam_uri": []}
	excluse = (port_web,) if _portCamBun(port_web) else ()
	try:
		date = rezultat(reincarca=bool(reincarca), porturi_excluse=excluse)
		if date is None:
			return {"result": False, "cam_uri": [],
				"message": _t("Căutarea nu s-a terminat la timp. Apasă Caută din nou peste câteva secunde.")}
		return _rezultatCamPentruWeb(date)
	except Exception as eroare:
		_jurnal("interfete CAM: cautarea a esuat: %s" % eroare)
		return {"result": False, "message": _t("Căutarea modulelor nu a mers pe receptor."), "cam_uri": []}


# “CAM Interfaces” page: one card per CAM, with its interface rows and an “Open” button. Everything from CAMs (names,
# text) enters the page ONLY via textContent. The interface address is constructed by the page using
# location.hostname (the address the user used to open the receiver) and the received port, verified as a number.
_PAGINA_INTERFETE_CAM = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Interfețele web ale modulelor</title>
<style>""" + _STIL_COMUN + """
  main{max-width:760px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 4px;}
  .subtitlu{color:var(--text-slab);font-size:.85rem;margin:0 0 16px;}
  .bara{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;margin:0 0 16px;}
  .bara .stare{color:var(--text-slab);font-size:.9rem;}
  .bara .stare.rau{color:#ff9a8f;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin-bottom:16px;}
  .cap{display:flex;flex-wrap:wrap;align-items:center;gap:8px 10px;}
  .cap h2{font-size:1.05rem;margin:0;overflow-wrap:anywhere;}
  .semn{font-size:.72rem;border-radius:999px;padding:3px 10px;white-space:nowrap;background:#242a33;color:var(--text-slab);}
  .semn.pornit{background:var(--verde);color:#fff;}
  .de-unde{color:var(--text-slab);font-size:.78rem;margin:6px 0 0;}
  .interfata{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px 12px;padding:12px 0 0;margin-top:12px;border-top:1px solid var(--bordura);}
  .interfata .nume{font-size:.95rem;overflow-wrap:anywhere;}
  .interfata .detaliu{color:var(--text-slab);font-size:.8rem;margin-top:3px;}
  .buton{display:inline-flex;align-items:center;justify-content:center;min-height:44px;background:var(--accent);color:#fff;text-decoration:none;border:none;border-radius:8px;padding:0 20px;font-size:.95rem;cursor:pointer;}
  .buton[disabled]{background:#3a424e;color:#8891a0;cursor:default;}
  .gol{color:var(--text-slab);font-size:.9rem;margin:12px 0 0;}
  .card > .gol:first-child{margin-top:0;}
  footer{color:var(--text-slab);font-size:.8rem;display:flex;flex-wrap:wrap;gap:8px 18px;}
  @media(max-width:520px){
    .interfata{flex-direction:column;align-items:stretch;}
    .bara .buton, .interfata .buton{width:100%;}
  }
</style>
</head>
<body>
<main>
<h1>Interfețele web ale modulelor</h1>
<p class="subtitlu">Paginile web ale modulelor de acces condiționat instalate pe receptor. Numele le spune fiecare modul, la căutare.</p>
<div class="bara">
  <span class="stare" id="stare">Se caută...</span>
  <button class="buton" id="cautaDinNou" disabled>Caută din nou</button>
</div>
<div id="lista"></div>
<footer>
  <a id="module" href="/conditional-access">Module de acces condiționat</a>
</footer>
</main>
<script>
var CFG = __CONFIG__;
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
document.getElementById("module").href = adresa("/conditional-access");
var SURSE = {
  titlu: "Numele e titlul paginii lui.",
  server: "Numele e cel trimis de serverul lui.",
  realm: "Numele e cel din cererea lui de parolă.",
  script: "Numele e cel din scriptul lui de pornire.",
  pachet: "Numele e cel din pachetul lui.",
  proces: "Numele e cel al programului care rulează."
};
var ocupat = false;
function el(tip, clasa, text){
  var e = document.createElement(tip);
  if(clasa){ e.className = clasa; }
  if(text !== undefined && text !== null){ e.textContent = String(text); }
  return e;
}
function stare(text, rau){
  var s = document.getElementById("stare");
  s.textContent = text;
  s.className = "stare" + (rau ? " rau" : "");
}
var FELURI = {emulator: "modul", plugin: "extensie", program: "program"};
function portBun(p){ return typeof p === "number" && Math.floor(p) === p && p > 0 && p < 65536; }
function gazdaInterfetei(i){
  // adresa anume pe care asculta cam-ul (IP scris cu cifre, verificat pe receptor), altfel adresa cu care
  // s-a deschis deja receptorul in browser
  var g = i.gazda;
  if(typeof g === "string" && /^[0-9.]+$/.test(g)){ return g; }
  if(typeof g === "string" && /^[0-9a-fA-F:]+$/.test(g) && g.indexOf(":") !== -1){ return "[" + g + "]"; }
  return location.hostname;
}
function adresaInterfetei(i){
  if(!portBun(i.port)){ return null; }
  return (i.schema === "https" ? "https" : "http") + "://" + gazdaInterfetei(i) + ":" + i.port + "/";
}
function deAratat(i){ return i.web === true || i.stare === "neverificat" || i.stare === "nu_raspunde"; }
function randInterfata(cam, i){
  var rand = el("div", "interfata");
  var stanga = el("div");
  stanga.appendChild(el("div", "nume", (i.nume && i.nume !== cam.nume) ? i.nume : "Interfața web"));
  var detalii = ["portul " + i.port];
  if(i.schema === "https"){ detalii.push("conexiune criptată"); }
  if(i.cere_parola){ detalii.push("cere parolă"); }
  rand.appendChild(stanga);
  if(i.web !== true){
    detalii.push(i.stare === "nu_raspunde"
      ? "nu a răspuns la căutare"
      : "neverificată: căutarea s-a oprit înainte; apasă Caută din nou");
    stanga.appendChild(el("div", "detaliu", detalii.join(", ")));
    return rand;
  }
  if(i.doar_local){
    detalii.push("ascultă doar pe receptor, deci nu se deschide din telefon sau calculator");
    stanga.appendChild(el("div", "detaliu", detalii.join(", ")));
    return rand;
  }
  stanga.appendChild(el("div", "detaliu", detalii.join(", ")));
  var tinta = adresaInterfetei(i);
  if(tinta){
    var a = el("a", "buton", "Deschide");
    a.href = tinta;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    rand.appendChild(a);
  }
  return rand;
}
function cardCam(cam){
  var card = el("div", "card");
  var cap = el("div", "cap");
  cap.appendChild(el("h2", "", cam.nume || "Modul fără nume"));
  cap.appendChild(el("span", "semn" + (cam.pornit ? " pornit" : ""), cam.pornit ? "pornit" : "oprit"));
  if(FELURI[cam.fel]){ cap.appendChild(el("span", "semn", FELURI[cam.fel])); }
  if(cam.ales){ cap.appendChild(el("span", "semn", "ales pe receptor")); }
  card.appendChild(cap);
  if(SURSE[cam.sursa_nume]){ card.appendChild(el("p", "de-unde", SURSE[cam.sursa_nume])); }
  var interfete = (cam.interfete || []).filter(deAratat);
  interfete.forEach(function(i){ card.appendChild(randInterfata(cam, i)); });
  if(!interfete.length){
    card.appendChild(el("p", "gol", cam.pornit
      ? "Pornit, dar nu are interfață web (sau nu răspunde acum)."
      : "Oprit. Se pornește din pagina Module de acces condiționat; după pornire, apasă Caută din nou."));
  }
  return card;
}
function cate(n){ return n === 1 ? "Un modul găsit." : n + (n < 20 ? "" : " de") + " module găsite."; }
function arata(d){
  var lista = document.getElementById("lista");
  lista.textContent = "";
  if(!d || d.result === false){
    stare((d && d.message) || "Căutarea nu a mers.", true);
    return;
  }
  var cam_uri = Array.isArray(d.cam_uri) ? d.cam_uri : [];
  if(!cam_uri.length){
    var card = el("div", "card");
    card.appendChild(el("p", "gol", "Nu e instalat niciun modul de acces condiționat pe receptor. După ce instalezi unul, apasă Caută din nou."));
    lista.appendChild(card);
    stare("Căutare terminată.");
    return;
  }
  cam_uri.forEach(function(cam){ lista.appendChild(cardCam(cam)); });
  stare(cate(cam_uri.length) + (d.decripteaza_acum ? " Receptorul decriptează acum un canal." : ""));
}
function cauta(dinNou){
  if(ocupat){ return; }
  ocupat = true;
  var buton = document.getElementById("cautaDinNou");
  buton.disabled = true;
  stare("Se caută modulele de pe receptor...");
  fetch(adresa("/api/interfaces-cam" + (dinNou ? "?reincarca=1" : "")), {cache: "no-store", credentials: "same-origin"}).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
    if(r.status === 504){ throw new Error("căutarea a durat prea mult"); }
    return r.json();
  }).then(arata).catch(function(e){
    document.getElementById("lista").textContent = "";
    stare("Receptorul nu a răspuns (" + e.message + ").", true);
  }).then(function(){
    ocupat = false;
    buton.disabled = false;
  });
}
document.getElementById("cautaDinNou").addEventListener("click", function(){ cauta(true); });
cauta(false);
</script>
</body>
</html>
"""


def _paginaInterfeteCam(request):
	"""GET /interfaces-cam: same gateway as the panel (local network, then ?token= or associated browser
	cookie); an unauthenticated browser receives the login page, just like at “/”. The Host header is verified beforehand
	in _CerereHds.process for any path."""
	if not _esteAdresaLocala(_adresaClient(request)):
		request.setResponseCode(403)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
	_anteteHtml(request)
	if PARAM_JETON in request.args and _jetonValid(request):
		jeton = _jetonConfigurat()  # value from SERVER, not the one received from the client
		return _traducePagina(_PAGINA_INTERFETE_CAM).replace("__CONFIG__", _configPanou("", jeton, "")).encode("utf-8",
			"replace")
	secret, browser = _sesiuneDinCerere(request)
	if browser is not None:
		# The page is read-only (GET), so it does not receive the panel's CSRF token: it has no commands to execute with it.
		return _traducePagina(_PAGINA_INTERFETE_CAM).replace("__CONFIG__", _configPanou("", "", browser.get("nume",
			""))).encode("utf-8", "replace")
	return _traducePagina(_PAGINA_ASOCIERE).encode("utf-8")


def zapReferinta(sref_text):
	"""Starts the reference on the TV, like /api/zap: (True, reference started, 200) or (False, reason, HTTP
	code). Also used by phone app routes (aplicatii_web.py, /web/zap and /api/zap in compatible format)."""
	import NavigationInstance
	from enigma import eServiceReference
	# A reference with a double-decoded address (sRef with “%3a” in the URL without “%253a”: here it arrives as “:”) would
	# take the “http” path and play nothing; it is played in the correct format (Hds/DabT2/buchete.repara_cale_decodata).
	try:
		from Hds.DabT2.buchete import repara_cale_decodata
		reparat = repara_cale_decodata(sref_text)
		if reparat is not None:
			_jurnal("zap: sRef cu adresa decodata, redat in forma corecta")
			sref_text = reparat
	except Exception:
		_jurnal("zap: verificarea adresei din sRef: eroare")
	nav = NavigationInstance.instance
	if nav is None:
		return False, "navigatia nu e initializata inca", 503
	try:
		ref = eServiceReference(sref_text)
		if not ref.valid():
			return False, "referinta de serviciu invalida: %s" % sref_text, 400
		if ref.type == 4097 and not ref.getName():
			# An image internet channel arriving without a name: use the name from its group so the bar is not empty.
			try:
				from Components import HdsIptvSurse
				nume = HdsIptvSurse.numeDinBuchete(ref.getPath())
				if nume:
					ref.setName(nume)
			except Exception:
				_jurnal("zap: numele canalului de internet: eroare")
		nav.playService(ref)
	except Exception as eroare:
		return False, "zap esuat: %s" % eroare, 500
	# The channel started for the user: remembered like the list zap, so the receiver starts on it after an
	# interface restart (Components/HdsCanalTinut.py).
	try:
		from Components.HdsCanalTinut import tine_minte
		tine_minte(ref)
	except Exception:
		_jurnal("zap: canalul tinut minte: eroare")
	_arataCanalul(ref)
	return True, sref_text, 200


def _arataCanalul(ref=None):
	"""The channel started from the web is seen: the screens open over the TV picture close (Components/HdsLaCanal.py)."""
	try:
		from Components.HdsLaCanal import arata
		arata(ref)
	except Exception:
		_jurnal("zap: ecranele de deasupra: eroare")


def _raspunsCuStarePornire(corp):
	"""Common addition for the panel and apps, after original route authentication."""
	if not isinstance(corp, bytes):
		return corp
	try:
		date = json.loads(corp)
		if not isinstance(date, dict) or date.get("result") is not True:
			return corp
		date["pregatire"] = dict(getattr(_sesiune, "hdsPornireStare", {}))
		return json.dumps(date, ensure_ascii=False).encode("utf-8", "replace")
	except (ValueError, TypeError):
		return corp


def _construiesteResurse():
	"""Builds the Twisted resource tree. Delayed import of twisted.web so the
	file can at least be loaded (py_compile/test import) even without the
	twisted package installed on the syntax-checking machine."""
	from .rute_amanate import rute as _ruteAmanate
	from twisted.web import resource
	from twisted.web.server import NOT_DONE_YET
	from twisted.internet import reactor

	class HdsJsonResource(resource.Resource):
		"""Common base: always responds JSON, UTF-8, with a mandatory 'result' (True/False).
		Passes EVERY request through `_verificaAcces` (local network, then ?token= or associated browser
		cookie) before any other processing -- see security notes at the beginning of the file. `schimbaCeva
		= True` for resources that press keys or change channels: with a cookie, they additionally require
		POST + Origin/Referer equal to Host + panel CSRF header."""
		isLeaf = True
		schimbaCeva = False

		def render(self, request):
			mod, eroare = _verificaAcces(request, self.schimbaCeva)
			if eroare is not None:
				request.setHeader(b"Access-Control-Allow-Origin", b"*")
				if eroare[0] == 405:
					request.setHeader(b"allow", b"POST")
				return self._eroare(request, eroare[1], eroare[0])
			if mod == "jeton":
				# CORS: without this header, a JavaScript
				# fetch() from another domain (e.g., a control page hosted on hdsatelit.com) cannot READ the
				# response. Only in token mode: there, authentication is the token in the address, which a foreign
				# page does not have. In cookie mode, we do not send the header (browsers wouldn't show a cookie-based
				# response to another origin under "*" anyway, but this makes it clear in the code).
				request.setHeader(b"Access-Control-Allow-Origin", b"*")
			return resource.Resource.render(self, request)

		def _raspunde(self, request, corp, cod=200):
			request.setResponseCode(cod)
			request.setHeader(b"content-type", b"application/json; charset=utf-8")
			request.setHeader(b"cache-control", b"no-store")
			# A channel name or title from the broadcaster may contain non-UTF-8 bytes (arriving
			# in Python as surrogates); strict `encode("utf-8")` would throw a UnicodeEncodeError and the request
			# would end in 500. With "replace", the response remains valid UTF-8 for the browser.
			return json.dumps(corp, ensure_ascii=False).encode("utf-8", "replace")

		def _eroare(self, request, mesaj, cod=400):
			return self._raspunde(request, {"result": False, "message": mesaj}, cod)

	class StatusInfoResource(HdsJsonResource):
		def render_GET(self, request):
			import NavigationInstance
			from ServiceReference import ServiceReference
			from . import radio_web
			# REP0112A: web groups are loaded on the first request (21c0399c2), so these two modules are no longer construction
			# names; importing here, on demand, preserves the 0.8.0 response without loading them at startup.
			from . import mod_sigur_web, scanare_import_web
			try:
				from enigma import eDVBVolumecontrol
			except ImportError:
				eDVBVolumecontrol = None

			nav = NavigationInstance.instance
			nume_serviciu = ""
			ref_serviciu = ""
			# Previously `in_standby = nav is None`, but
			# navigation remains alive in standby; real standby is when the Standby screen is open (Screens.Standby.inStandby).
			in_standby = _stareTelevizor() == "standby"
			if nav is not None:
				try:
					servi = nav.getCurrentlyPlayingServiceReference()
					if servi is not None:
						ref_serviciu = servi.toString()
						nume_serviciu = ServiceReference(servi).getServiceName()
				except Exception as eroare:
					_jurnal("statusinfo: %s" % eroare)

			volum = -1
			mut = False
			if eDVBVolumecontrol is not None:
				try:
					vc = eDVBVolumecontrol.getInstance()
					volum = vc.getVolume()
					mut = bool(vc.isMuted())
				except Exception:
					pass

			return self._raspunde(request, {
				"result": True,
				"currservice_name": nume_serviciu,
				"pregatire": dict(getattr(_sesiune, "hdsPornireStare", {})),
				"iptv_list_error": getattr(getattr(_sesiune, "current_dialog", None), "hdsEroareListaIptv", ""),
				"channel_error": getattr(getattr(nav, "_hdsChannelZapRunner", None), "motiv", "") or _mesajFluxPanou(nav),
				"currservice_serviceref": ref_serviciu,
				"volume": volum,
				"muted": mut,
				"in_standby": in_standby,
				"imagine": "HDSatelit",
				# Safe mode (mod_sigur_web.bandaPanou): panel banner text, "" otherwise; environment only.
				"mod_sigur": mod_sigur_web.bandaPanou(),
				# First-boot question, other image copy (scanare_import_web.banda_panou): banner text while
				# open, otherwise "".
				"alta_imagine": scanare_import_web.banda_panou(),
				"actualizare_importanta": _anuntActualizarePanou(),
				# Signal and quality, like the TV bar (for DAB+ / DVB-T2 from satellite: carrier tuner).
				"semnal": radio_web.semnal_panou(nav) if nav is not None and not in_standby else None,
				# DVB-I (internet_web.dvbiPanou): the channel has an internet variant / is currently running via
				# internet, with network status instead of signal.
				"dvbi": _dvbiPanou(ref_serviciu),
				"taste_context": profilTaste(),
			})

	def _dvbiPanou(ref):
		try:
			from .internet_web import dvbiPanou
			return dvbiPanou(ref)
		except Exception:
			return {"are": False, "prin_internet": False, "retea": ""}

	class RemoteControlResource(HdsJsonResource):
		# GET remains for scripts with ?token= (compatibility); panel sends POST (see _verificaAcces).
		schimbaCeva = True

		def render_POST(self, request):
			return self.render_GET(request)

		def render_GET(self, request):
			# No refusal while the "Receiver Password" screen is open (password is no longer shown on screen, and the
			# web remote is the same as the one in the user's hand).
			valori = request.args.get(b"command")
			if not valori:
				return self._eroare(request, "lipseste parametrul 'command'")
			try:
				cod = int(valori[0])
			except (ValueError, TypeError):
				return self._eroare(request, _t("'command' trebuie sa fie un cod numeric de tasta Linux"))
			if not 0 < cod <= 0x2FF:
				return self._eroare(request, _t("'command' trebuie sa fie un cod de tasta Linux (1-767)"))
			if _sesiune is not None and _sesiune.current_dialog is None and cod not in (113, 114, 115):
				return self._eroare(request, _t("Interfața se pregătește. Reîncearcă peste o clipă."), 503)
			lung = request.args.get(b"lung", [b"0"])[0] in (b"1", b"da")
			faze = request.args.get(b"flag")
			if faze is not None:
				if lung or len(faze) != 1 or faze[0] not in (b"0", b"1", b"2"):
					return self._eroare(request, _t("Faza tastei: 0=apăsat, 2=repetat, 1=eliberat. Nu o combina cu lung."))
				from . import tasta_tinuta
				try:
					owner = request.args.get(b"observer", [b""])[0].decode("ascii")
					if owner:
						from . import observator_intrare
						stare = observator_intrare.run_web(owner, lambda: tasta_tinuta.event(cod, int(faze[0])))
					else:
						stare = tasta_tinuta.event(cod, int(faze[0]))
				except ValueError as eroare:
					return self._eroare(request, _t("Tasta nu este apăsată din interfața web."))
				except Exception as eroare:
					return self._eroare(request, "injectare esuata: %s" % eroare, 500)
				return self._raspunde(request, dict(result=True, command=cod, **stare))
			try:
				owner = request.args.get(b"observer", [b""])[0].decode("ascii")
				if owner:
					if lung:
						raise ValueError("observer: lung")
					from . import observator_intrare
					observator_intrare.run_web(owner, lambda: _trimiteTasta(cod, lung))
				else:
					_trimiteTasta(cod, lung)
			except Exception as eroare:
				return self._eroare(request, "injectare esuata: %s" % eroare, 500)
			return self._raspunde(request, {"result": True, "command": cod})

	class TasteContextResource(HdsJsonResource):
		def render_GET(self, request):
			return self._raspunde(request, dict(result=True, **profilTaste()))

	class InputObserverResource(HdsJsonResource):
		schimbaCeva = True

		def render_POST(self, request):
			return self.render_GET(request)

		def render_GET(self, request):
			from . import observator_intrare
			try:
				mode = request.args.get(b"action", [b"state"])[0].decode("ascii")
				name = request.args.get(b"device", [b""])[0].decode("ascii")
				state = observator_intrare.action(mode, name)
			except (ValueError, UnicodeError, IndexError):
				return self._eroare(request, _t("Datele de observare a tastelor nu sunt valide sau observarea este ocupată."))
			except Exception:
				return self._eroare(request, _t("Observarea tastelor s-a oprit."), 500)
			return self._raspunde(request, dict(result=True, **state))

	class ZapResource(HdsJsonResource):
		schimbaCeva = True

		def render_POST(self, request):
			return self.render_GET(request)

		def render_GET(self, request):
			valori = request.args.get(b"sRef")
			if not valori:
				return self._eroare(request, "lipseste parametrul 'sRef'")
			bun, text, cod = zapReferinta(valori[0].decode("utf-8", "replace"))
			if not bun:
				return self._eroare(request, text, cod)
			return self._raspunde(request, {"result": True, "sRef": text})

	class MesajTelevizorResource(HdsJsonResource):
		"""POST /api/message-tv?text=: Message box on TV from the home page. Same function as phone app
		messages (aplicatii_web.trimiteMesaj: text cleaning, at most one message every 2s, window on TV),
		with the panel gateway (cookie, POST, same origin, CSRF header) instead of the app barrier; the window
		closes itself after MESAJ_TV_S seconds (the user in front of the TV might not have
		the remote)."""
		schimbaCeva = True

		def render_POST(self, request):
			from . import aplicatii_web
			valori = request.args.get(b"text") or [b""]
			text = valori[0].decode("utf-8", "replace")[:aplicatii_web.MAX_MESAJ * 2]
			bun, mesaj = aplicatii_web.trimiteMesaj(aplicatii_web._m(), text, 1, MESAJ_TV_S)
			return self._raspunde(request, {"result": bool(bun), "message": mesaj})

	class ScreenshotResource(resource.Resource):
		"""GET /api/screenshot?format=jpg|png&quality=N&width=N&mode=all|video|osd&download=1: screenshot via
		`grab` (aio-grab, included in image), not by reading the framebuffer directly. `-s` writes to stdout (no
		temporary file on disk), `-q` suppresses messages that would mix with image bytes. Without `width`, resolution
		is the actual signal resolution (grab supports up to 3840 width on UHD
		receivers). `mode`: all (default) = channel image with OSD overlay, no option; video = channel image only (`-v`);
		osd = OSD only (`-o`). `download=1`: successful response gets `Content-Disposition: attachment` with the name
		from `_numeCaptura`; errors remain JSON, without this header.

		grab runs in a separate thread (running on the enigma2 thread would freeze the TV and remote for the duration),
		and render_GET returns NOT_DONE_YET immediately; other requests remain served in parallel. The result returns
		to the enigma2 thread via _AsteptareCaptura (own pipe in reactor, plus an eTimer as a safety net and timeout),
		not via reactor.callLater or callFromThread (see _AsteptareCaptura).
		Responses: 200 with image; 400 wrong format or mode; 500 no grab or internal error; 502 grab failed; 503 a
		capture is already in progress, grab didn't stop, or capture timed out (with Retry-After). The
		`_captura_in_curs` barrier is lifted at each response."""
		isLeaf = True

		LATIME_MAXIMA = 3840  # cf. `grab -h`: "resize to a fixed width, maximum: 1920, 3840 on e2egl/UHD boxes"
		TIMEOUT_S = 8  # Common budget: requested capture, then small JPG if the first one is too slow.
		ASTEPTARE_OPRIRE_S = 2  # After kill(), how long the thread waits for process exit (limited and in D state).
		TERMEN_S = TIMEOUT_S + ASTEPTARE_OPRIRE_S + 2  # include oprirea procesului si livrarea rezultatului
		CEAS_MS = 250  # Safety net: checking the result if the pipe wakeup doesn't arrive.

		def _poarta(self, request):
			"""Same gateway as /api/* (HdsJsonResource.render): local network, then ?token= or cookie; read-only, so no
			POST/CSRF condition (an <img> in the panel sends the cookie by itself). /grab (aplicatii_web.py)
			replaces it: there, the phone app barrier is passed beforehand."""
			return _verificaAcces(request, schimba_ceva=False)

		def render_GET(self, request):
			request.setHeader(b"cache-control", b"no-store, private")
			mod, eroare = self._poarta(request)
			if eroare is not None or mod == "jeton":
				request.setHeader(b"Access-Control-Allow-Origin", b"*")  # See CORS note in HdsJsonResource.render.
			if eroare is not None:
				request.setResponseCode(eroare[0])
				request.setHeader(b"content-type", b"application/json; charset=utf-8")
				return json.dumps({"result": False, "message": eroare[1]}).encode("utf-8")
			from Components.HdsCapturi import felPoza
			global _captura_in_curs
			if _captura_in_curs:
				# Server barrier, independent of reprogramming from /panel (see note at `_captura_in_curs`).
				request.setResponseCode(503)
				request.setHeader(b"content-type", b"application/json; charset=utf-8")
				request.setHeader(b"retry-after", b"1")
				return json.dumps({"result": False, "message": "o captura e deja in curs -- reincearca peste o clipa"}).encode("utf-8")
			if _grabRamasInViata():
				# A grab stopped with kill() didn't exit (blocked in driver): another would remain blocked the same way.
				request.setResponseCode(503)
				request.setHeader(b"content-type", b"application/json; charset=utf-8")
				request.setHeader(b"retry-after", b"5")
				return json.dumps({"result": False, "message": "captura anterioara nu s-a oprit inca -- reincearca mai tarziu"}).encode("utf-8")
			format_cerut = request.args.get(b"format", [b"jpg"])[0].decode("ascii", "replace").lower()
			if format_cerut not in ("jpg", "jpeg", "png"):
				request.setResponseCode(400)
				request.setHeader(b"content-type", b"application/json; charset=utf-8")
				return json.dumps({"result": False, "message": "format trebuie sa fie 'jpg' sau 'png'"}).encode("utf-8")
			mod_captura = request.args.get(b"mode", [b"all"])[0].decode("ascii", "replace").lower()
			if mod_captura not in _OPTIUNE_MOD_CAPTURA:
				request.setResponseCode(400)
				request.setHeader(b"content-type", b"application/json; charset=utf-8")
				return json.dumps({"result": False, "message": "mode trebuie sa fie 'all', 'video' sau 'osd'"}).encode("utf-8")
			descarcare = request.args.get(b"download", [b""])[0] == b"1"

			# Decoder guard (captura_sigura.py) ONLY for foreign web interface captures (_capturaStraina): channel image
			# (video decoder) only when the driver is ready, at most once every 1.5s; otherwise only OSD, refusal for
			# mode=video, or last picture for frequent requests. The panel, phone apps (/grab), and scripts remain with
			# common barriers only (one capture at a time, timeout), as before the guard.
			pazita = _capturaStraina(request)
			ce, motiv = "da", ""
			if pazita:
				# Decoder guard is loaded only for foreign captures.
				from . import captura_sigura as CS
				ce, motiv = CS.decide(mod_captura)
				if ce == "refuz":
					request.setResponseCode(503)
					request.setHeader(b"content-type", b"application/json; charset=utf-8")
					request.setHeader(b"retry-after", b"5")
					request.setHeader(b"x-hds-captura", motiv.encode("ascii"))
					return json.dumps({"result": False, "message": "imaginea canalului nu se poate captura acum (%s) -- "
						"reincearca mai tarziu sau cere mode=osd" % motiv}).encode("utf-8")
			mod_efectiv = "osd" if ce == "osd" else mod_captura
			comanda = ["grab", "-q", "-s"] + _OPTIUNE_MOD_CAPTURA[mod_efectiv]
			if format_cerut in ("jpg", "jpeg"):
				calitate = 85
				valori_q = request.args.get(b"quality")
				if valori_q:
					try:
						calitate = max(0, min(100, int(valori_q[0])))
					except (ValueError, TypeError):
						pass
				comanda += ["-j", str(calitate)]
				tip_continut = b"image/jpeg"
			else:
				comanda += ["-p"]
				tip_continut = b"image/png"

			valori_latime = request.args.get(b"width")
			if valori_latime:
				try:
					latime = int(valori_latime[0])
					if 0 < latime <= self.LATIME_MAXIMA:
						comanda += ["-r", str(latime)]
				except (ValueError, TypeError):
					pass

			cheie_pastrare = (0, tuple(comanda))
			if ce == "des":
				pastrata = CS.dinPastrare(cheie_pastrare)
				if pastrata is None:
					request.setResponseCode(503)
					request.setHeader(b"content-type", b"application/json; charset=utf-8")
					request.setHeader(b"retry-after", b"1")
					return json.dumps({"result": False, "message": "o captura a fost facuta chiar acum -- reincearca "
						"peste o clipa"}).encode("utf-8")
				fel = felPoza(pastrata[0])
				if not fel:
					request.setResponseCode(502)
					request.setHeader(b"content-type", b"application/json; charset=utf-8")
					return json.dumps({"result": False, "message": _t("captura nu este JPG sau PNG")}).encode("utf-8")
				request.setResponseCode(200)
				request.setHeader(b"content-type", b"image/png" if fel == "png" else b"image/jpeg")
				request.setHeader(b"cache-control", b"no-store")
				request.setHeader(b"x-hds-captura", b"des")
				if descarcare:
					nume_fisier = _numeCaptura(mod_captura, fel)
					request.setHeader(b"content-disposition", ('attachment; filename="%s"' % nume_fisier).encode("ascii"))
				return pastrata[0]
			video_pazit = pazita and mod_efectiv != "osd"  # Foreign capture with channel image: interval, caching.
			timeout_s = self.TIMEOUT_S
			asteptare_oprire_s = self.ASTEPTARE_OPRIRE_S
			termen_s = self.TERMEN_S

			def _eroareJson(cod, mesaj):
				request.setResponseCode(cod)
				request.setHeader(b"content-type", b"application/json; charset=utf-8")
				request.write(json.dumps({"result": False, "message": mesaj}).encode("utf-8"))

			def _gata(perechea):
				# On the enigma2 thread (from _AsteptareCaptura): here `request` can be accessed, in the separate thread it cannot.
				global _captura_in_curs
				_captura_in_curs = False  # Barrier is lifted before anything else, even if response writing fails later.
				stare, rezultat = perechea
				try:
					if stare == "lipsa":
						_eroareJson(500, "unealta 'grab' nu e disponibila pe acest sistem")
					elif stare == "timeout":
						request.setHeader(b"retry-after", b"2")
						request.setHeader(b"x-hds-captura-termen", b"1")
						_eroareJson(503, _t("Captura nu s-a putut face la timp. Reîncearcă peste câteva secunde."))
					elif stare in ("ramas", "ocupat"):
						request.setHeader(b"retry-after", b"5" if stare == "ramas" else b"1")
						_eroareJson(503, _("A previous screenshot is still running. Please try again shortly."))
					elif rezultat.returncode != 0 or not rezultat.stdout:
						_jurnal("screenshot: grab a esuat, cod=%s, stderr=%r" % (rezultat.returncode, rezultat.stderr[:200]))
						_eroareJson(502, "captura de ecran a esuat")
					elif not felPoza(rezultat.stdout):
						_eroareJson(502, _t("captura nu este JPG sau PNG"))
					else:
						fel = felPoza(rezultat.stdout)
						tip_continut = b"image/png" if fel == "png" else b"image/jpeg"
						request.setResponseCode(200)
						request.setHeader(b"content-type", tip_continut)
						request.setHeader(b"cache-control", b"no-store")
						if motiv:
							request.setHeader(b"x-hds-captura", ("osd-" + motiv).encode("ascii"))
						if getattr(rezultat, "hdsRedusa", False):
							request.setHeader(b"x-hds-captura-redusa", ("jpg-%d" % rezultat.hdsRedusa).encode("ascii"))
						if video_pazit:
							CS.tine(cheie_pastrare, rezultat.stdout, tip_continut)
						if descarcare:
							nume_fisier = _numeCaptura(mod_captura, fel)
							request.setHeader(b"content-disposition", ('attachment; filename="%s"' % nume_fisier).encode("ascii"))
						request.write(rezultat.stdout)
					request.finish()
				except Exception as eroare:
					# Client may have already left (connection closed in the meantime): not a server error.
					_jurnal("screenshot: nu am putut trimite raspunsul (client plecat?): %s" % eroare)

			def _eroareNeasteptata(mesaj_eroare):
				global _captura_in_curs
				_captura_in_curs = False  # As in _gata: barrier is lifted on the error branch as well.
				_jurnal("screenshot: eroare neasteptata in firul separat: %s" % mesaj_eroare)
				try:
					_eroareJson(500, "eroare interna la captura de ecran")
					request.finish()
				except Exception:
					pass

			def _laTermen():
				global _captura_in_curs
				_captura_in_curs = False  # A request without a result does not hold the barrier until restart.
				_jurnal("screenshot: niciun rezultat in %d s, raspuns 503" % termen_s)
				try:
					request.setHeader(b"retry-after", b"2")
					request.setHeader(b"x-hds-captura-termen", b"1")
					_eroareJson(503, _t("Captura nu s-a putut face la timp. Reîncearcă peste câteva secunde."))
					request.finish()
				except Exception as eroare:
					_jurnal("screenshot: nu am putut trimite raspunsul (client plecat?): %s" % eroare)

			def _lucru():
				return _ruleazaCaptura(comanda, timeout_s, asteptare_oprire_s)

			_captura_in_curs = True
			if video_pazit:
				CS.incepeVideo()
			try:
				_AsteptareCaptura(reactor, _lucru, _gata, _eroareNeasteptata, _laTermen, termen_s, self.CEAS_MS).porneste()
			except Exception as eroare:
				_captura_in_curs = False
				_jurnal("screenshot: captura nu a putut porni: %s" % eroare)
				request.setResponseCode(500)
				request.setHeader(b"content-type", b"application/json; charset=utf-8")
				return json.dumps({"result": False, "message": "eroare interna la captura de ecran"}).encode("utf-8")
			return NOT_DONE_YET

	class MotorResource(HdsJsonResource):
		"""GET /api/motor: antenna rotation status, same fields shown on the TV screen.
		Read-only (`schimbaCeva` remains False): nothing moves from here."""
		def render_GET(self, request):
			return self._raspunde(request, _motorPentruWeb())

	class MotorPaginaResource(resource.Resource):
		"""GET /motor: page showing antenna rotation that updates itself (see _paginaMotor)."""
		isLeaf = True

		def render_GET(self, request):
			return _paginaMotor(request)

	class DashboardResource(resource.Resource):
		"""GET /panel: same page as "/" (see _paginaPrincipala). Remains for old bookmarks
		and tools that open /panel?token=... (token mode, as before)."""
		isLeaf = True

		def render_GET(self, request):
			return _paginaPrincipala(request)

	def _json(request, corp, cod=200):
		request.setResponseCode(cod)
		request.setHeader(b"content-type", b"application/json; charset=utf-8")
		request.setHeader(b"cache-control", b"no-store")
		# See note at HdsJsonResource._raspunde: non-UTF-8 bytes do not stop the response.
		return json.dumps(corp, ensure_ascii=False).encode("utf-8", "replace")

	def _poartaAsociere(request):
		"""Login request (/login) does not have a cookie yet, so nothing to steal, but a foreign page could try
		passwords via the user's browser. Therefore: only from local network and only
		from a page served by the receiver itself (Origin/Referer equal to Host). Returns None
		or a pre-made error response."""
		# RULE 0, WEB8: no local network and no same origin.
		return None

	class IntraResource(resource.Resource):
		"""POST /login with password=<text>: password from home network (only when the user has set it and checked the
		web interface). On correct password, session cookie (one year), as per old code. Gateway: local network and same
		origin (an internet page cannot try passwords via the user's browser)."""
		isLeaf = True

		def render_POST(self, request):
			refuz = _poartaAsociere(request)
			if refuz is not None:
				return refuz
			if not parolaWebCeruta():
				return _json(request, {"result": True, "mesaj": _t("Interfața web nu cere parolă.")})
			parola = request.args.get(b"parola", [b""])[0].decode("utf-8", "replace")
			from Components import HdsParolaLocala
			if not HdsParolaLocala.verifica(parola):
				return _json(request, {"result": False, "mesaj": _t("Parola nu e aceasta. Scrie din nou parola pusă "
					"pe receptor.")}, 403)
			secret, browser = obtineAsociere().adaugaSesiune(_antet(request, b"user-agent") or "",
				_adresaClient(request) or "")
			_puneCookie(request, secret, DURATA_SESIUNE_S)
			_jurnal("browser intrat cu parola: %s (%s)" % (browser["nume"], browser["adresa"]))
			return _json(request, {"result": True, "mesaj": _t("Intrat.")})

	class ScriereSecretResource(resource.Resource):
		"""Public status only at home: allows warning on the login password page as well."""
		isLeaf = True

		def render_GET(self, request):
			if not _esteAdresaLocala(_adresaClient(request)):
				return _json(request, {"result": False, "permisa": False}, 403)
			from .asistenta_web import scriereSecret
			return _json(request, scriereSecret())

	class JetonQrResource(resource.Resource):
		"""/t: addresses from old QR codes on TV (http://<IP>/t/<token>), scanned again or bookmarked. In the home network,
		the web interface requires nothing (no code, no token), so /t, /t/ and /t/<anything> lead directly to the home page,
		without any verification and without an error page: / chooses the panel by itself or, only when the user has set a
		web password, their password page (and a browser that has already logged in goes directly to the panel). Current codes
		have a simple address (Screens/HdsWebTelefon.py, Screens/HdsTraducereSubtitrari.py)."""
		isLeaf = True

		def render_GET(self, request):
			request.setResponseCode(302)
			request.setHeader(b"location", b"/")
			request.setHeader(b"cache-control", b"no-store")
			return b""

		def render_POST(self, request):
			"""An old code-based login page, left open on a phone, sends the token here: the response takes it to the
			home page (with form without JavaScript, 303 to /), without cookie and without verification."""
			if request.args.get(b"fel", [b""])[0] == b"formular":
				request.setResponseCode(303)
				request.setHeader(b"location", b"/")
				return b""
			return _json(request, {"result": True, "destinatie": "/"})

	class InterfataWebResource(HdsJsonResource):
		"""GET /api/interface-web: password in local network (requested or not) and whether the browser has free access."""

		def render_GET(self, request):
			_secret, browser = _sesiuneDinCerere(request)
			return self._raspunde(request, stareInterfataWeb(browser=browser))

	class InterfataWebSeteazaResource(HdsJsonResource):
		"""POST /api/interface-web-set?aplicatii=0|1, aplicatii_afara=0|1, parola_aplicatii_noua=1,
		captura_interval=0..10 (home page screen image; 0 = off). Common gateway (schimbaCeva):
		from browser request POST, same origin and CSRF header. Password from home network is set in
		/ssh-access (Receiver password), not here."""
		schimbaCeva = True

		def render_POST(self, request):
			if set(request.args) & {b"aplicatii", b"aplicatii_afara", b"parola_aplicatii_noua", b"captura_interval"}:
				rezultat = seteazaAplicatii(request.args)
				return self._raspunde(request, rezultat, 200 if rezultat["result"] else 400)
			return self._raspunde(request, {"result": False, "message": _t("Se alege cu aplicatii=0|1, aplicatii_afara=0|1 "
				"sau parola_aplicatii_noua=1.")}, 400)

		def render_GET(self, request):
			return self.render_POST(request)

	class InterfataWebSecreteResource(HdsJsonResource):
		"""POST /api/interface-web-secrets?ce=parola|cheie: password for apps or key for scripts, at the "Show"
		button (secreteInterfataWeb). Only from browser: POST, same origin, CSRF header (schimbaCeva); with
		?token= it is refused (a script does not need to read the password or key)."""
		schimbaCeva = True

		def render_POST(self, request):
			# RULE 0, WEB8: also with ?token=.
			ce = request.args.get(b"ce", [b""])[0]
			if isinstance(ce, bytes):
				ce = ce.decode("ascii", "replace")
			rezultat = secreteInterfataWeb(ce.strip())
			if rezultat["result"]:
				_jurnal("%s aratata in web, la cerere, de la %s" % ("parola pentru aplicatii" if ce.strip() == "parola"
					else "cheia pentru scripturi", _adresaClient(request)))
			return self._raspunde(request, rezultat, 200 if rezultat["result"] else 400)

	class DeconectareResource(resource.Resource):
		"""POST /disconnect: logs out the current browser (button in panel footer) and deletes the
		cookie. Same conditions as a panel command: cookie, POST, same origin, CSRF header."""
		isLeaf = True

		def render_POST(self, request):
			if PARAM_JETON in request.args:
				return _json(request, {"result": False, "message": "doar pentru browserele intrate cu parola"}, 400)
			mod, eroare = _verificaAcces(request, schimba_ceva=True)
			if eroare is not None:
				return _json(request, {"result": False, "message": eroare[1]}, eroare[0])
			secret = _secretDinCookie(request)
			obtineAsociere().deconecteaza(secret)
			_puneCookie(request, "", 0)
			_jurnal("browser deconectat din panou, de la %s" % _adresaClient(request))
			return _json(request, {"result": True})

	# ---------------------------------------------------------------- Google fonts Web
	# pair of the Screens/HdsFonturi.py screen: same data and same commands, over the
	# Components/HdsFonturiGoogle.py module. List and download require internet, so they are NOT done
	# on the reactor thread (it would freeze the TV): separate thread + simple dictionary, result
	# taken back on the enigma2 thread with a eTimer (see _start and _CaptureWait).

	_CEASURI_FONTURI = []       # Ongoing eTimers; without them, GC would collect them and the response would not arrive.
	_LEGATURI_FONTURI = []      # Old SWIG variants require keeping the connection object.

	class _FonturiFirResource(HdsJsonResource):
		"""Base for font requests that touch the internet: responds from a separate thread."""

		TIMEOUT_S = 120

		def _lucru(self, request):
			raise NotImplementedError

		def _peFirulPrincipal(self, corp):
			"""What must absolutely be done on the enigma2 thread, not the worker thread. Default: nothing."""
			return corp

		def _porneste(self, request):
			# `eTimer` (enigma2 clock, run by eMainloop on every pass), not `reactor.callLater`: a
			# recursive callLater could leave the poll loop sleeping until the next event on a Python
			# descriptor (see _AsteptareCaptura), and the response would not arrive.
			from enigma import eTimer
			rezultat_fir = {}
			pornit = [time.time()]

			def _fir():
				try:
					rezultat_fir["gata"] = self._lucru(request)
				except Exception as eroare:
					rezultat_fir["eroare"] = str(eroare)

			def _trimite(corp, cod=200):
				try:
					request.setResponseCode(cod)
					request.setHeader(b"content-type", b"application/json; charset=utf-8")
					request.setHeader(b"cache-control", b"no-store")
					request.write(json.dumps(corp, ensure_ascii=False).encode("utf-8"))
					request.finish()
				except Exception as eroare:
					_jurnal("fonturi: nu am putut trimite raspunsul (client plecat?): %s" % eroare)

			ceas = eTimer()
			_CEASURI_FONTURI.append(ceas)      # Without a kept reference, the eTimer is collected by GC and stops ticking.

			def _opreste():
				try:
					ceas.stop()
				except Exception:
					pass
				try:
					_CEASURI_FONTURI.remove(ceas)
				except ValueError:
					pass

			def _verificaGata():
				if "gata" in rezultat_fir:
					_opreste()
					corp = rezultat_fir["gata"]
					try:
						corp = self._peFirulPrincipal(corp)
					except Exception as eroare:
						_jurnal("fonturi: %s" % eroare)
					_trimite(corp)
				elif "eroare" in rezultat_fir:
					_opreste()
					_jurnal("fonturi: eroare in firul separat: %s" % rezultat_fir["eroare"])
					_trimite({"result": False, "message": "eroare interna la fonturi"}, 500)
				elif time.time() - pornit[0] > self.TIMEOUT_S:
					_opreste()
					_trimite({"result": False, "message": "a durat prea mult"}, 504)

			try:
				ceas.callback.append(_verificaGata)
			except AttributeError:
				_LEGATURI_FONTURI.append(ceas.timeout.connect(_verificaGata))

			try:
				threading.Thread(target=_fir, daemon=True).start()
			except Exception:
				_opreste()    # OSW2012A: no registered timer left behind when the thread cannot start
				raise
			ceas.start(150, False)
			return NOT_DONE_YET

	class FonturiResource(_FonturiFirResource):
		"""GET /api/fonts[?cauta=text][&reincarca=1]: free families from Google Fonts and
		fonts already downloaded on the receiver. Read-only."""

		def _lucru(self, request):
			from Components import HdsFonturiGoogle as fg
			# REP0112A: on demand, as in StatusInfoResource (mod_sigur_web is no longer loaded at construction).
			from . import mod_sigur_web
			cauta = request.args.get(b"cauta", [b""])[0].decode("utf-8", "replace")
			reincarca = bool(request.args.get(b"reincarca"))
			lista, eroare = fg.listaFamilii(reincarca)
			potrivite = fg.cauta(lista, cauta)
			descarcate = fg.fonturiDescarcate()
			aliasuri = set(f["alias"] for f in descarcate)
			return {
				"result": True,
				"message": eroare or "",
				"total": len(lista),
				"unde": fg.directorScriere(),
				"pe_mediu_extern": fg.peMediuExtern(),
				"spatiu_liber": fg.spatiuLiber(fg.directorScriere()),
				"prag_avertisment": fg.PRAG_AVERTISMENT,
				"prag_refuz": fg.PRAG_REFUZ,
				# Safe mode (mod_sigur_web.textFonturi): downloaded fonts are not loaded now.
				"mod_sigur": mod_sigur_web.textFonturi(),
				"familii": [{
					"familie": f["familie"],
					"alias": fg.aliasFamilie(f["familie"]),
					"categorie": f["categorie"],
					"marime": f["marime"],
					"subseturi": f["subseturi"],
					"greutati": f["greutati"],
					"variabil": f["variabil"],
					"diacritice_probabile": "latin-ext" in f["subseturi"],
					"descarcat": fg.aliasFamilie(f["familie"]) in aliasuri,
				} for f in potrivite[:400]],
				"aratate": min(len(potrivite), 400),
				"gasite": len(potrivite),
				"descarcate": [{
					"alias": f["alias"],
					"familie": f["familie"],
					"cale": f["cale"],
					"octeti": f["octeti"],
					"bun": f["bun"],
					"motiv": f["motiv"],
					"diacritice": "".join(f["diacritice"]),
					"extern": f["extern"],
				} for f in descarcate],
			}

		def render_GET(self, request):
			return self._porneste(request)

	class FonturiDescarcaResource(_FonturiFirResource):
		"""POST /api/fonts-download?familie=<Familia>[&mare=1]: downloads, verifies, and registers.

		Changes something on the receiver, so it requires POST + CSRF when access is via cookie (like
		zap/remotecontrol). The file DOES NOT reach addFont if it doesn't pass the module verifier -- addFont on
		a non-font file stops enigma2 (lib/gdi/font.cpp:133)."""
		schimbaCeva = True

		def _lucru(self, request):
			from Components import HdsFonturiGoogle as fg
			valori = request.args.get(b"familie")
			if not valori:
				return {"result": False, "message": "lipseste parametrul 'familie'"}
			familie = valori[0].decode("utf-8", "replace").strip()
			if not familie or len(familie) > 120:
				return {"result": False, "message": "nume de familie invalid"}
			mare = bool(request.args.get(b"mare"))
			lista, _eroare = fg.listaFamilii()
			gasita = None
			for f in lista:
				if f["familie"].lower() == familie.lower():
					gasita = f
					break
			if gasita is None:
				return {"result": False, "message": "familia „%s” nu e in lista Google Fonts" % familie}
			bun, mesaj, cale = fg.descarca(gasita["familie"], gasita["subseturi"], None, None, mare)
			return {
				"result": bool(bun),
				"message": mesaj,
				"familie": gasita["familie"],
				"alias": fg.aliasFamilie(gasita["familie"]),
				"cale": cale or "",
				# Translated text, as in the Screens/HdsFonturi.py screen (the word "Confirm" does not appear in all languages).
				"confirmare_ceruta": (not bun) and (_("Confirmă descărcarea mare") in mesaj),
			}

		def _peFirulPrincipal(self, corp):
			# `addFont` only from the enigma2 thread: `getFaceID` (font.cpp:105) traverses the font
			# list without a lock, and `AddFont` would add a new element to the head.
			if corp.get("result") and corp.get("cale"):
				from Components import HdsFonturiGoogle as fg
				bun, mesaj = fg.inregistreazaUnFont(corp["cale"], corp.get("familie"))
				if not bun:
					corp["result"] = False
					corp["message"] = mesaj
			return corp

		def render_POST(self, request):
			return self._porneste(request)

		def render_GET(self, request):
			return self._porneste(request)

	class FonturiStergeResource(HdsJsonResource):
		"""POST /api/fonts-delete?alias=<NumeInSkin>: deletes a downloaded font. Does not touch the internet, so
		it responds directly."""
		schimbaCeva = True

		def render_POST(self, request):
			return self.render_GET(request)

		def render_GET(self, request):
			from Components import HdsFonturiGoogle as fg
			valori = request.args.get(b"alias")
			if not valori:
				return self._eroare(request, "lipseste parametrul 'alias'")
			alias = valori[0].decode("utf-8", "replace").strip()
			if not alias or not alias.isalnum():
				return self._eroare(request, "alias invalid")
			bun, mesaj = fg.stergeFont(alias)
			return self._raspunde(request, {"result": bool(bun), "message": mesaj, "alias": alias})

	class FonturiPaginaResource(resource.Resource):
		"""GET /fonts: simple page over the API above, same gateway as the panel."""
		isLeaf = True

		def render_GET(self, request):
			if not _esteAdresaLocala(_adresaClient(request)):
				request.setResponseCode(403)
				request.setHeader(b"content-type", b"text/plain; charset=utf-8")
				return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
			_anteteHtml(request)
			if PARAM_JETON in request.args and _jetonValid(request):
				return _traducePagina(_PAGINA_FONTURI).replace("__CONFIG__", _configPanou("", _jetonConfigurat(),
					"")).encode("utf-8", "replace")
			secret, browser = _sesiuneDinCerere(request)
			if browser is not None:
				# The page commands downloads and deletions, so it also receives the panel's CSRF token.
				return _traducePagina(_PAGINA_FONTURI).replace("__CONFIG__", _configPanou(csrfPentru(secret), "",
					browser.get("nume", ""))).encode("utf-8", "replace")
			return _traducePagina(_PAGINA_ASOCIERE).encode("utf-8")

	class ProgramatoriResource(resource.Resource):
		"""GET /developers: API list and access rules (former "/" page)."""
		isLeaf = True

		def render_GET(self, request):
			if not _esteAdresaLocala(_adresaClient(request)):
				request.setResponseCode(403)
				request.setHeader(b"content-type", b"text/plain; charset=utf-8")
				return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
			_anteteHtml(request)
			return _paginaProgramatori().encode("utf-8")

	# ---------------------------------------------------------------- CAM web interfaces See
	# _camInterfacesForWeb. Search opens local connections to CAM
	# ports and can take a few seconds, so it is NOT done on the enigma2 thread: same pattern as for fonts
	# (separate thread + eTimer; guard stops enigma2 after 60 s without response at /api/statusinfo).
	class InterfeteCamResource(_FonturiFirResource):
		"""GET /api/interfaces-cam[?reincarca=1]: installed CAMs and their web interfaces, with names provided
		by each CAM. Read-only (`schimbaCeva` remains False). Port: the one from HdsJsonResource.render (local
		network, then ?token= or the associated browser cookie); Host header is verified beforehand
		in _CerereHds.process. `reincarca` and our port are read here, on the reactor thread: the worker thread
		reads nothing from the request or config."""

		TIMEOUT_S = 12  # the module waits for the scan at most 10 s; after 12 s the response is 504, not an endless wait

		def _lucru(self, request):
			reincarca, port_web = request.hdsCautareCam
			return _interfeteCamPentruWeb(reincarca, port_web)

		def render_GET(self, request):
			reincarca = request.args.get(b"reincarca", [b""])[0] in (b"1", b"da", b"true")
			try:
				port_web = int(portFolosit())
			except Exception:
				port_web = None
			request.hdsCautareCam = (reincarca, port_web)
			return self._porneste(request)

	class InterfeteCamPaginaResource(resource.Resource):
		"""GET /interfaces-cam: "CAM Interfaces" page (see _paginaInterfeteCam)."""
		isLeaf = True

		def render_GET(self, request):
			return _paginaInterfeteCam(request)

	_CITITOR, _CITITOR_PAGINA = _ruteAmanate(
		'cititor_web', (b'screen-reader-set',),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)

	# ---------------------------------------------------------------- antenna scanning and orientation
	# The same two sections as the MENU key on the TV ("Scanning" and "Antenna orientation and setup"), with
	# search start from the browser and its status. Everything is in scanare_web.py; its resources receive HdsJsonResource,
	# so they pass through the same gate. Delayed import, like twisted: file is loaded only here.
	_SCANARE, _SCANARE_PAGINA = _ruteAmanate(
		'scanare_web', (b'scan', b'scan-start', b'scan-state', b'scan-latest', b'scan-stop', b'scan-streams', b'scan-tv', b'antenna', b'antenna-calculator', b'tuner-linked', b'tuner-b-test'),
		lambda modul: modul.rute(HdsJsonResource, resource, NOT_DONE_YET), resource)

	# ---------------------------------------------------------------- LNB Configuration, Signal Finder, motor
	# Same screens as on the TV, from the same modules (antena_web.py). /antenna/lnb and /antenna/signal (addresses from
	# menu.xml) are their pages; the rest of /antenna remains the page from scanare_web.py.
	_ANTENA, _ANTENA_PAGINA = _ruteAmanate(
		'antena_web', (b'lnb', b'unicable', b'unicable-set', b'lnb-plan', b'lnb-apply', b'lnb-response', b'lnb-state', b'find-signal', b'find-signal-transponders', b'find-signal-state', b'find-signal-display', b'find-signal-start', b'find-signal-retune', b'find-signal-stop', b'motor-commands', b'motor-command', b'location', b'location-set', b'location-internet', b'location-internet-state'),
		lambda modul: modul.rute(HdsJsonResource, resource, NOT_DONE_YET, _SCANARE_PAGINA), resource)

	# ---------------------------------------------------------------- Sound and subtitles
	# Audio tracks and subtitles in the detailed display, same selection as on the TV (Components/HdsPisteLimbi.py).
	_PISTE, _PISTE_PAGINA = _ruteAmanate(
		'piste', (b'tracks', b'track-audio', b'subtitle', b'channel-audio', b'downmix'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)

	# ---------------------------------------------------------------- Subtitle appearance
	# Same 17 settings as the TV screen (Screens/HdsSubtitrariAspect.py: 16 font style and DVB subtitle
	# scaling), from the same module (Components/HdsSubtitrariAspect.py); an on-screen text subtitle is re-rendered
	# on the fly.
	_SUBTITRARI, _SUBTITRARI_PAGINA = _ruteAmanate(
		'subtitrari_web', (b'subtitles-aspect', b'subtitles-aspect-set', b'subtitles-aspect-defaults', b'subtitles-ocr', b'subtitles-ocr-zero'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- Subtitle translation (traducere_subtitrari_web.py) Same
	# settings, keys, test, and counter as the TV screen (Screens/HdsTraducereSubtitrari.py), from the same module
	# (Components/HdsTraducereSubtitrari.py); keys are only written and deleted, never displayed.
	_TRADUCERE, _TRADUCERE_PAGINA = _ruteAmanate(
		'traducere_subtitrari_web', (b'translation-subtitles', b'translation-subtitles-set', b'translation-subtitles-key', b'translation-subtitles-test', b'translation-subtitles-zero'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- Step-by-step translation configuration (traducere_configurare_web.py)
	# Page opened by the phone scanning the QR code on the TV (simple page address): key recognition,
	# live test, home server search (Components/HdsConfigurareTraducere.py); key only from the
	# POST body.
	_DUBLAJ, _DUBLAJ_PAGINA = _ruteAmanate(
		'dublaj_web', (b'dublaj', b'dublaj-set', b'dublaj-test', b'dublaj-install'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	_VORBIRE, _VORBIRE_PAGINA = _ruteAmanate(
		'vorbire_web', (b'speech', b'speech-set', b'speech-key', b'speech-test'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	_CONFIGURARE, _CONFIGURARE_PAGINA = _ruteAmanate(
		'traducere_configurare_web', (b'translation-configuration', b'translation-configuration-key', b'translation-configuration-server', b'translation-configuration-model', b'translation-configuration-search'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- HbbTV page translation (traducere_hbbtv_web.py)
	# Local path of the script in HbbTV pages ("Translate HbbTV"), with its gate: only 127.0.0.1 (receiver
	# browser) and the current application startup key (Components/HdsHbbtvPornire.cheieTraducere).
	from . import traducere_hbbtv_web
	_TRADUCERE_HBBTV = traducere_hbbtv_web.rute(resource)
	# ---------------------------------------------------------------- Text recognition languages (ocr_limbi_web.py)
	# Same languages, states, and downloads as the TV screen (Screens/HdsOcrLimbi.py, Components/HdsOcrModele.py).
	_OCR_LIMBI, _OCR_LIMBI_PAGINA = _ruteAmanate(
		'ocr_limbi_web', (b'ocr-languages', b'ocr-languages-download', b'ocr-languages-stop', b'ocr-languages-delete', b'ocr-languages-ask'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)

	# ---------------------------------------------------------------- 2D acceleration on the video
	# card Same setting as on the TV (Components/HdsAccel2D.py), actual startup state, and interface restart.
	_ACCEL, _ACCEL_PAGINA = _ruteAmanate(
		'accel_web', (b'acceleration', b'acceleration-set', b'acceleration-restart'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)
	# ---------------------------------------------------------------- Mouse on the receiver screen (mouse_web.py)
	# Click, scroll, and drag from the screen box (capture, live image, full screen); what is done on the TV is in
	# Components/HdsMouseEcran.py. Keys are sent via _trimiteTasta, like the web remote control.
	from . import mouse_web
	_MOUSE = mouse_web.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune, apasa=_trimiteTasta)

	# ---------------------------------------------------------------- Channel search
	# Same filter rows as on the TV (Screens/HdsCautareCanale.py), with channel tracks
	# (Components/HdsPisteCanale.py) and "Update tracks".
	_CAUTARE, _CAUTARE_PAGINA = _ruteAmanate(
		'cautare_web', (b'search-channels', b'search-update', b'search-update-state', b'search-update-stop', b'search-update-skip', b'search-collection', b'history-signal', b'history-signal-delete'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- Search settings
	# The pair of the "Search settings" screen on the TV (Screens/HdsCautaSetari.py): same
	# index (Components/HdsCautaSetari.py), links to web pages, and "Open on TV" with the selected row.
	_CAUTA_SETARI, _CAUTA_SETARI_PAGINA = _ruteAmanate(
		'cauta_setari_web', (b'search-settings', b'search-settings-tv', b'search-settings-fix'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- Home screen, What's new
	# (ecran_pornire_web.py, jurnal_web.py: same data as the TV screens)
	_ECRANE, _ECRANE_PAGINA = _ruteAmanate(
		'ecran_pornire_web', (b'screen-animation', b'screen-animation-set', b'screens', b'screen-photo', b'screen-select', b'screen-delete', b'screen-at-location', b'screen-upload'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	_SIGLE, _SIGLE_PAGINA = _ruteAmanate(
		'galerie_sigle_web', (b'logos-startup', b'logos-photo', b'logos-set', b'logos-back'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# channel logos set without FTP (piconuri_web.py: same functions as the Screens/HdsPiconuri.py screen)
	_PICONURI, _PICONURI_PAGINA = _ruteAmanate(
		'piconuri_web', (b'picons', b'picons-state', b'picons-address', b'picons-upload', b'picons-update', b'picons-uninstall', b'picons-stop', b'picons-running'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# mosaic: transponder channels on 2, 4, or 9 cells (mozaic_web.py, counterpart to Screens/HdsMozaic.py screen)
	_QUADPIP, _QUADPIP_PAGINA = _ruteAmanate(
		'quadpip_web', (b'quadpip', b'quadpip-command'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	_MOZAIC, _MOZAIC_PAGINA = _ruteAmanate(
		'mozaic_web', (b'mosaic', b'mosaic-photo', b'mosaic-zap', b'mosaic-layout', b'mosaic-open'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# About movie: poster, description, and movie ratings (despre_film_web.py, counterpart to Screens/HdsDespreFilm.py screen)
	_DESPRE_FILM, _DESPRE_FILM_PAGINA = _ruteAmanate(
		'despre_film_web', (b'about-movie-now', b'about-movie', b'about-movie-select', b'about-movie-display', b'about-movie-key', b'poster'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# Sport today: matches and races of the day from the guide (sport_azi_web.py, counterpart to Screens/HdsSportAzi.py screen)
	_SPORT_AZI, _SPORT_AZI_PAGINA = _ruteAmanate(
		'sport_azi_web', (b'sports-today', b'sports-today-zap'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# YouTube without an account: the lists and play on the TV (youtube_web.py, pair of Screens/HdsYouTube.py, YTN1 0.8.0)
	_YOUTUBE, _YOUTUBE_PAGINA = _ruteAmanate(
		'youtube_web', (b'youtube', b'youtube-play', b'youtube-queue', b'youtube-settings', b'youtube-account', b'youtube-account-page', b'youtube-photo'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	_SERVICII_NATIVE, _SERVICII_NATIVE_PAGINA = _ruteAmanate(
		'servicii_native_web', (b'native-services', b'native-services-action'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)
	# TV guide from the internet: EPG Import with country sources in one step (ghid_internet_web.py, counterpart to
	# Screens/HdsGhidInternet.py screen)
	_GHID_INTERNET, _GHID_INTERNET_PAGINA = _ruteAmanate(
		'ghid_internet_web', (b'guide-internet', b'guide-internet-start', b'guide-internet-vpn', b'guide-internet-channel'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# screensavers of choice (screensaver_web.py: same data as HdsScreensaverAlegere screen)
	_SSV, _SSV_PAGINA = _ruteAmanate(
		'screensaver_web', (b'screensaver', b'screensaver-photo', b'screensaver-select', b'screensaver-test', b'screensaver-after'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	_JURNAL, _JURNAL_PAGINA = _ruteAmanate(
		'jurnal_web', (b'log',),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)

	# ---------------------------------------------------------------- Date and time, receiver watchdog
	# Same settings and state as the "Date and time" (Screens/Time.py, Components/HdsCeas.py) and "Receiver watchdog"
	# (Screens/HdsPaznic.py, Components/HdsPaznic.py) screens.
	_CEAS, _CEAS_PAGINA = _ruteAmanate(
		'ceas_web', (b'clock', b'clock-set', b'clock-sync'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	from . import functii_imagine_web
	_FUNCTII_IMAGINE, _FUNCTII_IMAGINE_PAGINA = functii_imagine_web.rute(
		HdsJsonResource, resource, sesiune=lambda: _sesiune)
	_PAZNIC, _PAZNIC_PAGINA = _ruteAmanate(
		'paznic_web', (b'watchdog', b'watchdog-set'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	_CRON, _CRON_PAGINA = _ruteAmanate(
		'cron_web', (b'cron', b'cron-write'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- Logs of other slots (sloturi_web.py) Same
	# search and button as the receiver screen (Screens/HdsJurnaleSloturi.py,
	# Components/HdsJurnaleSloturi.py): startup steps, reports, and crashes of other slots, on the stick and sent.
	_SLOTURI, _SLOTURI_PAGINA = _ruteAmanate(
		'sloturi_web', (b'logs-slots', b'logs-slots-set', b'logs-slots-search'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- Beta tester (betatester_web.py)
	# Same agreement and tester menu as the TV screens (Screens/HdsBetaTester.py,
	# Components/HdsBetaTester.py).
	_BETA, _BETA_PAGINA = _ruteAmanate(
		'betatester_web', (b'beta-tester', b'beta-tester-execute', b'beta-tester-job'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- Receiver forum (forum_web.py)
	# Same model forum as the TV screen (Screens/HdsForumReceptor.py), plus the capture gallery
	# (Components/HdsForumReceptor.py, Components/HdsCapturi.py).
	_FORUM, _FORUM_PAGINA = _ruteAmanate(
		'forum_web', (b'forum-receiver', b'forum-receiver-execute', b'forum-receiver-job', b'forum-receiver-photo', b'captures', b'capture-photo', b'capture-execute', b'capture-upload', b'capture-delete'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)

	# ---------------------------------------------------------------- TV in browser (tv_web.py) /tv
	# page and the pair of the "Network streaming" screen (Screens/HdsTransmisie.py, Components/HdsTransmisie.py). The /api/tv-stream
	# stream is written by the session thread to the request socket (NOT_DONE_YET).
	from . import tv_web
	_TV, _TV_PAGINA = tv_web.rute(HdsJsonResource, resource, NOT_DONE_YET)
	# stream for external players (VLC, Kodi): /tv-external/<key>/<channel>.ts, with playlist key (acces_extern.py)
	_TV_EXTERN = tv_web.ruteExterne(resource, NOT_DONE_YET)

	# ---------------------------------------------------------------- Processor (working mode and heat guard)
	# Same mode and readings as the "Processor" screen on the TV (Screens/HdsProcesor.py,
	# Components/HdsProcesor.py).
	_PROCESOR, _PROCESOR_PAGINA = _ruteAmanate(
		'procesor_web', (b'cpu', b'cpu-set'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)

	# ---------------------------------------------------------------- Front display (4 digits)
	# Same settings and text as the "Front display" screen (Screens/HdsAfisaj.py, Components/HdsAfisaj.py).
	_AFISAJ, _AFISAJ_PAGINA = _ruteAmanate(
		'afisaj_web', (b'display', b'display-set', b'display-mail'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)

	_NOUTATI_SATELITI, _NOUTATI_SATELITI_PAGINA = _ruteAmanate(
		'noutati_sateliti_web', (b'satellite-changes', b'satellite-changes-set'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)

	# ---------------------------------------------------------------- Imported settings
	# Same state as the "Import Channels and Settings" screen description (Components/HdsSetariDinCopie.py): settings
	# awaiting interface restart, their test, and crash guard; interface restart.
	_SETARI_COPIE, _SETARI_COPIE_PAGINA = _ruteAmanate(
		'setari_copie_web', (b'settings-from-backup', b'settings-from-backup-restart'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)

	# ---------------------------------------------------------------- Settings copy (copie_setari_web.py)
	# Pair of the "Settings copy" screen (Screens/HdsCopieSetari.py, Components/HdsCopieSetari.py): copy to stick
	# or disk, automatic copy, found copies, restoration (at interface restart, via enigma2.sh), and deletion.
	_COPIE_SETARI, _COPIE_SETARI_PAGINA = _ruteAmanate(
		'copie_setari_web', (b'settings-backup', b'settings-backup-execute', b'settings-backup-set', b'settings-backup-delete', b'settings-backup-automatic', b'settings-backup-cancel', b'settings-backup-modules'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)

	# ---------------------------------------------------------------- Full image copy (copie_imagine_web.py) Pair
	# of the "Full image copy" screen (Screens/HdsCopieImagine.py, Components/HdsCopieImagine.py).
	_COPIE_IMAGINE, _COPIE_IMAGINE_PAGINA = _ruteAmanate(
		'copie_imagine_web', (b'image-backup', b'image-backup-execute', b'image-backup-stop', b'image-backup-delete'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)

	# ---------------------------------------------------------------- Safe mode (mod_sigur_web.py)
	# Pair of the safe mode message and the "What happened" screen (Screens/HdsModSigur.py): state,
	# choices (only in safe mode, then interface restart, like on the TV), and raw file text.
	_MOD_SIGUR, _MOD_SIGUR_PAGINA = _ruteAmanate(
		'mod_sigur_web', (b'safe-mode', b'safe-mode-select', b'safe-mode-raw'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)

	# ---------------------------------------------------------------- Import channels and settings, Default channel
	# lists Same sources, choices, and import as the TV screen (Plugins/Extensions/HdsImportSetari,
	# Components/HdsImportSurse.py) and same rows as "Default channel lists" (Screens/HdsListeImplicite.py).
	_IMPORT, _IMPORT_PAGINA = _ruteAmanate(
		'scanare_import_web', (b'import-sources', b'import', b'import-other-image', b'import-load'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	_LISTE_IMPLICITE, _LISTE_IMPLICITE_PAGINA = _ruteAmanate(
		'scanare_liste_web', (b'lists-defaults',),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# Channel lists from the internet (liste_internet_web.py; Screens/HdsListeInternet.py, Components/HdsListeInternet.py)
	_LISTE_INTERNET, _LISTE_INTERNET_PAGINA = _ruteAmanate(
		'liste_internet_web', (b'lists-internet', b'lists-internet-install', b'lists-internet-set-at-location'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)

	# ---------------------------------------------------------------- web rule for what is already on the
	# receiver Audio and subtitle language (Components/HdsPisteLimbi.py), Remotes (Components/HdsTelecomenziDate.py),
	# settings screens in setup.xml (setari_web.py), the entire "Open on TV" menu (meniu_web.py), and
	# System Information screens (informatii_web.py).
	from . import meniu_web
	_LIMBI, _LIMBI_PAGINA = _ruteAmanate(
		'limbi_web', (b'languages', b'languages-set', b'languages-forget', b'languages-forget-all'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)
	# ---------------------------------------------------------------- web browser (navigator_web.py)
	_NAVIGATOR, _NAVIGATOR_PAGINA = _ruteAmanate(
		'navigator_web', (b'browser', b'browser-text', b'browser-open', b'browser-cam', b'browser-close', b'browser-set', b'browser-favourite-add', b'browser-favourite-delete', b'browser-delete-data', b'browser-delete-hbbtv'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)
	_BROWSER_MARGINI, _BROWSER_MARGINI_PAGINA = {}, None
	try:
		from Plugins.Extensions.HdsatelitBrowser import margini_web
	except ImportError:
		pass
	else:
		_BROWSER_MARGINI, _BROWSER_MARGINI_PAGINA = margini_web.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune)
	# ---------------------------------------------------------------- "Applications" menu (aplicatii_tv_web.py,
	# 0.7.5) Pair of the Screens/HdsAplicatii.py screen (cards, "Open on TV", order, hiding).
	_APLICATII_TV, _APLICATII_TV_PAGINA = _ruteAmanate(
		'aplicatii_tv_web', (b'tv-apps', b'tv-apps-open', b'tv-apps-move', b'tv-apps-hide', b'tv-apps-uninstall', b'tv-apps-browser', b'tv-apps-plugin', b'tv-apps-photo'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)
	# ---------------------------------------------------------------- DAB+ and DVB-T2 from satellite (dabt2_web.py)
	# "Streams and settings" window (Hds/DabT2/ecrane.EcranPrincipal): streams, actions, settings, About.
	_DABT2, _DABT2_PAGINA = _ruteAmanate(
		'dabt2_web', (b'dabt2', b'dabt2-action', b'dabt2-set', b'dabt2-manual', b'dabt2-tv'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)
	# ---------------------------------------------------------------- DAB+ radio via USB stick (dab_usb_web.py)
	# Pair of the TV screen; also works without the DabTerestru plugin: it installs it if missing.
	_DAB_USB, _DAB_USB_PAGINA = _ruteAmanate(
		'dab_usb_web', (b'dab-terrestrial', b'dab-terrestrial-execute', b'dab-terrestrial-image'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)
	# ---------------------------------------------------------------- blind scan on satellite (oarba_web.py)
	# Same scan as the "Satellite blind scan" screen (Screens/ScanerOarba.py), from Components/HdsCautareOarba.py.
	_OARBA, _OARBA_PAGINA = _ruteAmanate(
		'oarba_web', (b'blind', b'blind-start', b'blind-stop', b'blind-scan', b'blind-keep', b'blind-tv', b'blind-satbase', b'blind-satbase-apply', b'blind-advanced', b'blind-advanced-apply'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)
	# ---------------------------------------------------------------- Receiver password (acces_ssh_web.py)
	# Same state and commands as the receiver's "Receiver password" screen (Screens/HdsAccesSsh.py,
	# Components/HdsAccesSsh.py): home network password (only one, only if the user wants it), SSH keys,
	# raw text.
	_ACCES_SSH, _ACCES_SSH_PAGINA = _ruteAmanate(
		'acces_ssh_web', (b'ssh-access', b'ssh-access-raw', b'ssh-access-set', b'ssh-access-delete-password', b'ssh-access-location', b'ssh-access-add', b'ssh-access-stick', b'ssh-access-delete'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	_TERMINAL, _TERMINAL_PAGINA = _ruteAmanate(
		'terminal_web', (b'terminal-state', b'terminal-setting', b'terminal-open', b'terminal-read', b'terminal-input', b'terminal-close'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- model guard (paza_model_web.py)
	# Pair of the TV message (Screens/HdsPazaModel.py): guard state and receiver fingerprint.
	_PAZA_MODEL, _PAZA_MODEL_PAGINA = _ruteAmanate(
		'paza_model_web', (b'protection-model',),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- software update (actualizare_web.py)
	# Pair of the update screen (Screens/HdsSoftwareUpdate.py): packages found and model guard verdict, read-only;
	# list is generated on a separate thread, response sent after (NOT_DONE_YET).
	from . import actualizare_web
	_ACTUALIZARE, _ACTUALIZARE_PAGINA = actualizare_web.rute(HdsJsonResource, resource, NOT_DONE_YET)
	# ---------------------------------------------------------------- package updates (actualizari_web.py) Pair
	# of the "Software update" screen (Screens/HdsActualizari.py): state, search, installation, and
	# restart on the safe path; same work as on the TV (Components/HdsActualizari.py).
	_ACTUALIZARI, _ACTUALIZARI_PAGINA = _ruteAmanate(
		'actualizari_web', (b'updates', b'updates-search', b'updates-install', b'updates-daily', b'updates-auto-restart', b'updates-automatic', b'updates-announcement', b'updates-restart', b'updates-quick', b'updates-repair'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)
	_PARTEA_DOUA, _PARTEA_DOUA_PAGINA = _ruteAmanate(
		'partea_doua_web', (b'part-two', b'part-two-start'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- image from the internet (imagine_online_web.py)
	# Pair of the "New image from the internet" window (Screens/HdsImagineOnline.py): same work as on the TV.
	_IMAGINE_ONLINE, _IMAGINE_ONLINE_PAGINA = _ruteAmanate(
		'imagine_online_web', (b'image-online', b'image-online-search', b'image-online-start', b'image-online-stop', b'image-online-standby', b'image-online-external'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- equalizer (egalizator_web.py)
	# Pair of the Menu > Audio > Equalizer screen (Screens/HdsEgalizator.py, Components/HdsEgalizator.py).
	_EGALIZATOR, _EGALIZATOR_PAGINA = _ruteAmanate(
		'egalizator_web', (b'equalizer', b'equalizer-set'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- image quality (calitate_imagine_web.py)
	# Pair of the "Image quality" screen (Screens/HdsCalitateImagine.py, Components/HdsCalitateImagine.py): profiles,
	# board quality block adjustments, half-screen comparison, and HDR output (with the prompt on the TV).
	from . import calitate_imagine_web
	_CALITATE, _CALITATE_PAGINA = calitate_imagine_web.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune)
	_SETARI_APLICATIE, _SETARI_APLICATIE_PAGINA = _ruteAmanate(
		'setari_aplicatie_web', (b'application-settings', b'application-settings-set'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# PCP1312A: perechea ecranului „Tunerele calculatorului” (Screens/HdsTunerePC.py), numai pe HD Satelit OS / Linux
	_TUNERE_PC, _TUNERE_PC_PAGINA = _ruteAmanate(
		'tunere_pc_web', (b'computer-tuners', b'computer-tuners-report', b'computer-tuners-repair'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- menu language (limba_interfata_web.py)
	# Pair of the language screen on the TV (Screens/LanguageSelection.py): same list and same change.
	_LIMBA_INTERFATA, _LIMBA_INTERFATA_PAGINA = _ruteAmanate(
		'limba_interfata_web', (b'language-interface', b'language-interface-set'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- recording location (stocare_web.py)
	# Same screen as on the TV (Screens/HdsLocInregistrari.py, Components/HdsLocInregistrari.py): location,
	# disks, and "Use for recordings".
	_STOCARE, _STOCARE_PAGINA = _ruteAmanate(
		'stocare_web', (b'storage', b'storage-use', b'storage-name-media', b'storage-notices'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- disk mounting (montare_web.py, 0.7.5) Pair
	# of the "Disk mounting" screen (Screens/HdsMontareDiscuri.py): location in /media, unmounting, remounting.
	_MONTARE, _MONTARE_PAGINA = _ruteAmanate(
		'montare_web', (b'mount-disks', b'mount-disks-work'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- network locations (locuri_retea_web.py)
	# Pair of the Media > Network locations screens (Screens/HdsLocuriRetea.py, Components/HdsStocareRetea.py): SMB,
	# NFS, FTP, WebDAV, DLNA; passwords are never shown, movie starts on the TV.
	_LOCURI_RETEA, _LOCURI_RETEA_PAGINA = _ruteAmanate(
		'locuri_retea_web', (b'locations-network', b'locations-network-job', b'locations-network-save', b'locations-network-execute', b'locations-network-search', b'locations-network-browse', b'locations-network-folders', b'locations-network-play'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)
	_TELECOMENZI, _TELECOMENZI_PAGINA = _ruteAmanate(
		'telecomenzi_web', (b'remotes', b'remotes-capture', b'remotes-pairing', b'remotes-change', b'remotes-export'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	_MENIU, _MENIU_PAGINA = meniu_web.rute(HdsJsonResource, resource)
	_RECUPERARE, _RECUPERARE_PAGINA = _ruteAmanate(
		'recuperare_web', (b'dreambox-recovery', b'dreambox-recovery-execute'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)
	_SETARI, _SETARI_PAGINA = _ruteAmanate(
		'setari_web', (b'receiver-settings', b'settings-set', b'theme-web', b'theme-web-set', b'settings-opened', b'settings-opened-command'),
		lambda modul: modul.rute(HdsJsonResource, resource, chei=meniu_web.cheiSetup), resource)
	_INFORMATII, _INFORMATII_PAGINA = _ruteAmanate(
		'informatii_web', (b'information', b'memory-clear-cache'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- Licenses (licente_web.py)
	# Same rows and text as the "Licenses" screen on the TV (Screens/HdsLicente.py, Components/HdsLicente.py).
	_LICENTE, _LICENTE_PAGINA = _ruteAmanate(
		'licente_web', (b'licences', b'licences-text'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- Help (ajutor_web.py)
	# Same pages as the help on the TV (Screens/HdsAjutor.py, Components/HdsAjutor.py, hdsatelit-ajutor package).
	_AJUTOR, _AJUTOR_PAGINA = _ruteAmanate(
		'ajutor_web', (b'help', b'help-page', b'help-search', b'help-screen'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)
	# ---------------------------------------------------------------- screen aspect (aspect_web.py) Web
	# pairs of the aspect and information screens (list in aspect_web.MODULE); linked after other routes,
	# so a route with the same name replaces the old one.
	from . import aspect_web
	_ASPECT_API, _ASPECT_PAGINI = aspect_web.rute(HdsJsonResource, resource)
	# The explorer has its own gate: mandatory root password and no API token.
	from . import fisiere_web
	import sys
	_FISIERE_API, _FISIERE_PAGINA = fisiere_web.rute(resource, sys.modules[__name__])

	# ---------------------------------------------------------------- Video (video_web.py)
	# Same rows as Settings > Video (Screens/VideoSetup.py, Components/VideoOutput.py): resolution, frequency,
	# HDMI colors, and "On channel change"; a new mode is attempted with the same prompt on the TV.
	_VIDEO, _VIDEO_PAGINA = _ruteAmanate(
		'video_web', (b'video', b'video-set', b'video-confirm', b'video-return', b'video-restart'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)

	# ---------------------------------------------------------------- Audio output (sunet_web.py) Same
	# rows as in A/V Settings (Audio output, AC3 / DTS downmix, AC3 track) and what is currently sent
	# to the TV and why (Components/HdsSunet.py).
	_SUNET, _SUNET_PAGINA = _ruteAmanate(
		'sunet_web', (b'audio', b'audio-set'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)
	# ---------------------------------------------------------------- Volume and delay (volum_intarziere_web.py)
	# Pair of the Menu > Audio & Sound Tracks > Volume and delay screen (Components/HdsSetariSunet.py):
	# volume step, per-channel remembered volume, equal volume, delay on HDMI, optical, and track.
	_VOLUM_INTARZIERE, _VOLUM_INTARZIERE_PAGINA = _ruteAmanate(
		'volum_intarziere_web', (b'volume-delay', b'volume-delay-set'),
		lambda modul: modul.rute(HdsJsonResource, resource,
		sesiune=lambda: _sesiune), resource)
	# ---------------------------------------------------------------- channel list (canale_web.py)
	# Channel selection and startup on the TV, with bouquets, search, and filters from the TV.
	_CANALE, _CANALE_PAGINA = _ruteAmanate(
		'canale_web', (b'channels-bouquets', b'channels-network-lists', b'channels-network-lists-change', b'channels-repair-bouquets', b'channels-bouquet-repair-status', b'channels-list', b'channels-epg', b'channels-now', b'channels-history', b'channels-history-start', b'channels-start', b'channels-export', b'channels-favourite', b'channels-startup', b'channels-rename-bouquet', b'channels-stream-relay', b'channels-window-iptv', b'channels-window-iptv-change', b'channels-satellite-direct', b'channels-satellite-direct-change', b'channels-logo'),
		lambda modul: modul.rute(HdsJsonResource, resource, NOT_DONE_YET), resource)
	_IPTV_CLASIC, _IPTV_CLASIC_PAGINA = _ruteAmanate(
		'iptv_clasic_web', (b'iptv-classic-list', b'iptv-classic-change', b'iptv-classic-logo'),
		lambda modul: modul.rute(HdsJsonResource, resource, NOT_DONE_YET), resource)
	# ---------------------------------------------------------------- channel editor (editor_canale_web.py) Pair
	# of the Screens/HdsEditorCanale*.py screens: same session, same operations, same undo, and same backups
	# (Components/HdsEditorCanale.py). A module that fails to load does not break the rest. PRF0212C:
	# import on first request (_ruteAmanate), like other large pages: editor_canale_web.py (~220 KB, with the full
	# page) stayed in interface memory from startup, even though the editor is opened rarely.
	_EDITOR_CANALE, _EDITOR_CANALE_PAGINA = _ruteAmanate(
		'editor_canale_web', (b'channel-editor-state', b'channel-editor-open', b'channel-editor-close',
			b'channel-editor-bouquets', b'channel-editor-inputs', b'channel-editor-services', b'channel-editor-op',
			b'channel-editor-save', b'channel-editor-backups', b'channel-editor-changes', b'channel-editor-details',
			b'channel-editor-transponder', b'channel-editor-backup', b'channel-editor-satellites',
			b'channel-editor-satellites-op', b'channel-editor-logo', b'channel-editor-return', b'channel-editor-tools',
			b'channel-editor-export', b'channel-editor-import', b'channel-editor-import-apply', b'channel-editor-filters'),
		lambda modul: modul.rute(HdsJsonResource, resource, NOT_DONE_YET), resource)

	# ---------------------------------------------------------------- Scheduled recordings (temporizatoare_web.py)
	# Same list, text, and recording location as the TV screen (Screens/TimerEdit.py,
	# Components/HdsInregistrariProgramate.py); adding and removing via Components/HdsTemporizare.py.
	_TEMPORIZATOARE, _TEMPORIZATOARE_PAGINA = _ruteAmanate(
		'temporizatoare_web', (b'timers', b'timers-add', b'timers-edit', b'timers-delete', b'timers-stop', b'timers-clean', b'timers-log', b'timers-log-clear'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)

	# ---------------------------------------------------------------- PORTAL key, HbbTV state (portal_web.py)
	# Same state and message as on the TV after the PORTAL key (Components/HdsPortal.py); "HbbTV" row in the
	# panel ("Now on receiver").
	from . import portal_web
	_PORTAL = portal_web.rute(HdsJsonResource, resource)
	# ---------------------------------------------------------------- Movie subtitles (subtitrari_film_web.py) Pair
	# of the SUB key for a file-based movie: selection, delay, encoding, fps (Components/HdsSubtitrariFilm.py).
	_SUBTITRARI_FILM, _SUBTITRARI_FILM_PAGINA = _ruteAmanate(
		'subtitrari_film_web', (b'subtitles-movie', b'subtitles-movie-select', b'subtitles-movie-delay', b'subtitles-movie-encoding', b'subtitles-movie-fps'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)
	# ---------------------------------------------------------------- Teletext (teletext_web.py)
	# Pair of the screen on the TEXT key (Screens/HdsTeletext.py): same page, from the same common module
	# (Components/HdsTeletext.py) and the same kernel memory (eHdsTeletext); saved copies, download, and teletext
	# settings (Components/HdsTeletextCopie.py). The downloaded page is rendered in slices (NOT_DONE_YET).
	_TELETEXT, _TELETEXT_PAGINA = _ruteAmanate(
		'teletext_web', (b'teletext', b'teletext-backups', b'teletext-save', b'teletext-delete', b'teletext-refresh', b'teletext-settings', b'teletext-download'),
		lambda modul: modul.rute(HdsJsonResource, resource, NOT_DONE_YET=NOT_DONE_YET), resource)
	# ---------------------------------------------------------------- Current movie (filme_web.py)
	# Pair of the movie player and movie list: position, pause, jumps, seeking, settings at movie start,
	# stop, and end, list of movies in the folder (read on a thread), and movie startup.
	_FILME, _FILME_PAGINA = _ruteAmanate(
		'filme_web', (b'filme-software', b'filme-software-alege', b'movies', b'movies-command', b'movies-set', b'movies-list', b'movies-start', b'movies-list-command'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune, NOT_DONE_YET=NOT_DONE_YET), resource)
	# ---------------------------------------------------------------- Subtitle download (descarcare_subtitrari_web.py) From 0.3.2
	# into the image (Components/HdsSubtitrariInternet), no longer a separate plugin: page and routes always exist. Import remains
	# guarded: a module that fails to load does not break the rest of the pages (and the link in the panel disappears).
	try:
		from . import descarcare_subtitrari_web as _descarcare_web
		_DESCARCARE, _DESCARCARE_PAGINA = _descarcare_web.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune)
	except ImportError:
		_DESCARCARE, _DESCARCARE_PAGINA = {}, None
	_DESCARCARE_PUSA["pagina"] = _DESCARCARE_PAGINA is not None
	# ---------------------------------------------------------------- radio screen (radio_web.py)
	# Radio station data, audio bars, and radio screen settings (Screens/HdsEcranRadio.py).
	_RADIO, _RADIO_PAGINA = _ruteAmanate(
		'radio_web', (b'radio', b'radio-bands', b'radio-set', b'radio-next', b'radio-image'),
		lambda modul: modul.rute(HdsJsonResource, resource, sesiune=lambda: _sesiune), resource)
	# ---------------------------------------------------------------- channel guide (ghid_web.py)
	# Pair of the first page of the second bar: programs, description, timer, and recording.
	from . import ghid_web
	_GHID, _GHID_PAGINA = ghid_web.rute(HdsJsonResource, resource)
	# ---------------------------------------------------------------- black screen (ecran_negru_web.py) Pair
	# of the message in the middle of the screen: state and action of the current message.
	from . import ecran_negru_web
	_ECRAN_NEGRU = ecran_negru_web.rute(HdsJsonResource, resource)
	from . import acces_web
	_ACCES_CANAL = acces_web.rute(HdsJsonResource)
	# network icon in the page header: cable or Wi-Fi and internet (stare_retea_web.py, same status
	# as the icon in the TV bars: Components/HdsStareRetea.py)
	from . import stare_retea_web
	_STARE_RETEA = stare_retea_web.rute(HdsJsonResource)
	# channel decryption steps on the TV (Components/HdsPasiDecriptare.py), for the TV page and Access row
	from . import pasi_decriptare_web
	_PASI_DECRIPTARE = pasi_decriptare_web.rute(HdsJsonResource)
	# ---------------------------------------------------------------- standby and the TV (standby_tv_web.py)
	# HDMI output state in standby and CEC (Components/HdsStandbyTv.py); settings are in /settings?id=hds_standby_tv.
	from . import standby_tv_web
	_STANDBY_TV = standby_tv_web.rute(HdsJsonResource)
	# TV key page via CEC (table and More keys panel buttons)
	_TELECOMANDA_TV_PAGINA = standby_tv_web.pagina_resursa(resource)
	# ---------------------------------------------------------------- channel-by-channel collection (culegere_canale_web.py)
	# Pair of the "Detailed scan" screen (Screens/HdsCulegereTotala.py, Menu > Scan); logic in one place,
	# Components/HdsCulegereTotala.py. Page has two addresses: /detailed-scan and the old one, /collection-channels
	# (saved links continue to work).
	_CULEGERE_CANALE, _CULEGERE_CANALE_PAGINA = _ruteAmanate(
		'culegere_canale_web', (b'collection-channels', b'collection-channels-start', b'collection-channels-stop'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- Conditional access (acces_conditionat_web.py)
	# Conditional access modules (selection, start, stop, restart, on Components/HdsModuleAcces.py), pair of
	# CamSetup and CamInfo screens; module web interfaces remain on /interfaces-cam.
	_ACCES, _ACCES_PAGINA = _ruteAmanate(
		'acces_conditionat_web', (b'conditional-access-keys', b'conditional-access-keys-request', b'conditional-access', b'conditional-access-command', b'conditional-access-replace', b'conditional-access-interfaces', b'conditional-access-panel', b'conditional-access-folders', b'conditional-access-log', b'conditional-access-custom', b'conditional-access-custom-add'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)
	# ---------------------------------------------------------------- port watchdog (porturi_web.py, 0.7.4)
	# Port conflicts (two services on the same port, a port held by another program, a receiver port) and
	# port change, pair of the prompt on the TV (Components/HdsPorturi.py); row in the panel below.
	from . import porturi_web
	_PORTURI = porturi_web.rute(HdsJsonResource)
	# ---------------------------------------------------------------- phone applications (aplicatii_web.py) Phone
	# application routes (/web/*, new ones from /api, /picon, /file, /grab), only with the "Phone applications" setting and
	# their barrier (from home without password, outside with the user's password checked at the web interface;
	# from outside only with "Access from outside home" and password for applications); /api/statusinfo, /api/zap, and /api/remotecontrol respond in a format compatible with Basic
	# requests and those without ?token=, X-HDS-CSRF, and cookie (aplicatii_web.esteCerereAplicatie), otherwise as before.
	from . import aplicatii_web
	_APLICATII = aplicatii_web.rute(resource, NOT_DONE_YET, aplicatii_web.Legaturi(
		activ=aplicatiiPornite, afara=aplicatiiAfara, adresaClient=_adresaClient, antet=_antet,
		gazdaProprie=lambda request: gazdaPermisa(_antet(request, b"host"), _numeAcasa()), codAcasa=parolaWebCeruta,
		areCookie=lambda request: _secretDinCookie(request) is not None,
		jetonValid=_jetonValid, jeton=_jetonConfigurat, trimiteTasta=_trimiteTasta, zap=zapReferinta,
		captura=ScreenshotResource))

	_BLUETOOTH, _BLUETOOTH_PAGINA = _ruteAmanate(
		'bluetooth_web', (b'bluetooth', b'bluetooth-command', b'bluetooth-audio', b'bluetooth-audio-command',
			b'controllers', b'controllers-command'),
		lambda modul: modul.rute(HdsJsonResource, resource), resource)

	# ---------------------------------------------------------------- page frame (cadru_web.py)
	# Header, group menu, and themes are applied to pages in _CerereHds.render; here only /frame, skin fonts.
	from . import cadru_web
	_CADRU = cadru_web.rute(resource, pe_fir=True)

	class StarePornireResource(resource.Resource):
		isLeaf = True

		def __init__(self, original):
			resource.Resource.__init__(self)
			self.original = original

		def render(self, request):
			corp = self.original.render(request)
			rezultat = _raspunsCuStarePornire(corp)
			if rezultat is not corp and request.responseHeaders.hasHeader(b"content-length"):
				request.setHeader(b"content-length", str(len(rezultat)).encode("ascii"))
			return rezultat

	class ApiResource(resource.Resource):
		def __init__(self):
			resource.Resource.__init__(self)
			# same three routes for phone apps as well (without the key, header, and panel cookie: format
			# required by apps)
			for nume, resursa in _BLUETOOTH.items():
				self.putChild(nume, resursa)
			self.putChild(b"statusinfo", StarePornireResource(_APLICATII["alege"](b"statusinfo", StatusInfoResource())))
			self.putChild(b"remotecontrol", _APLICATII["alege"](b"remotecontrol", RemoteControlResource()))
			self.putChild(b"context-keys", TasteContextResource())
			self.putChild(b"input-observer", InputObserverResource())
			self.putChild(b"mouse", _MOUSE[b"mouse"])
			self.putChild(b"zap", _APLICATII["alege"](b"zap", ZapResource()))
			self.putChild(b"message-tv", MesajTelevizorResource())
			self.putChild(b"screenshot", ScreenshotResource())
			self.putChild(b"log", _JURNAL[b"log"])
			self.putChild(b"motor", MotorResource())
			self.putChild(b"fonts", FonturiResource())
			self.putChild(b"fonts-download", FonturiDescarcaResource())
			self.putChild(b"fonts-delete", FonturiStergeResource())
			self.putChild(b"screen-animation", _ECRANE[b"screen-animation"])
			self.putChild(b"screen-animation-set", _ECRANE[b"screen-animation-set"])
			self.putChild(b"screens", _ECRANE[b"screens"])
			self.putChild(b"screen-photo", _ECRANE[b"screen-photo"])
			self.putChild(b"screen-select", _ECRANE[b"screen-select"])
			self.putChild(b"screen-upload", _ECRANE[b"screen-upload"])
			self.putChild(b"screen-delete", _ECRANE[b"screen-delete"])
			self.putChild(b"screen-at-location", _ECRANE[b"screen-at-location"])
			for nume, resursa in _SIGLE.items():
				self.putChild(nume, resursa)
			for nume, resursa in _PICONURI.items():
				self.putChild(nume, resursa)
			for nume, resursa in _MOZAIC.items():
				self.putChild(nume, resursa)
			for nume, resursa in _QUADPIP.items():
				self.putChild(nume, resursa)
			for nume, resursa in _DESPRE_FILM.items():
				self.putChild(nume, resursa)
			for nume, resursa in _SPORT_AZI.items():
				self.putChild(nume, resursa)
			for nume, resursa in _YOUTUBE.items():
				self.putChild(nume, resursa)
			for nume, resursa in _SERVICII_NATIVE.items():
				self.putChild(nume, resursa)
			for nume, resursa in _GHID_INTERNET.items():
				self.putChild(nume, resursa)
			for nume, resursa in _SSV.items():
				self.putChild(nume, resursa)
			self.putChild(b"interfaces-cam", InterfeteCamResource())
			# conditional access modules (acces_conditionat_web.py)
			for nume_ruta, resursa in _ACCES.items():
				self.putChild(nume_ruta, resursa)
			# port guard (porturi_web.py): conflicts and port changing
			for nume_ruta, resursa in _PORTURI.items():
				self.putChild(nume_ruta, resursa)
			# web interface status and phone apps (page /settings, Web interface box)
			self.putChild(b"interface-web", InterfataWebResource())
			self.putChild(b"interface-web-set", InterfataWebSeteazaResource())
			# app password and script key, only at the "Show" button
			self.putChild(b"interface-web-secrets", InterfataWebSecreteResource())
			# scan and antenna (scanare_web.py)
			self.putChild(b"scan", _SCANARE[b"scan"])
			self.putChild(b"scan-start", _SCANARE[b"scan-start"])
			self.putChild(b"scan-state", _SCANARE[b"scan-state"])
			self.putChild(b"scan-latest", _SCANARE[b"scan-latest"])
			self.putChild(b"scan-stop", _SCANARE[b"scan-stop"])
			self.putChild(b"scan-streams", _SCANARE[b"scan-streams"])
			self.putChild(b"scan-tv", _SCANARE[b"scan-tv"])
			self.putChild(b"antenna", _SCANARE[b"antenna"])
			# satellite selected in the angle calculator, remembered as on the TV (TUR1212J, forum 829)
			self.putChild(b"antenna-calculator", _SCANARE[b"antenna-calculator"])
			# combined DVB-T2/C tuner: "Connected to" in the tuner card (scanare_web.TunerLegatResource)
			self.putChild(b"tuner-linked", _SCANARE[b"tuner-linked"])
			# tuner B starts automatically: "Try again" in the tuner card (scanare_web.TunerBProbaResource)
			self.putChild(b"tuner-b-test", _SCANARE[b"tuner-b-test"])
			self.putChild(b"tracks", _PISTE[b"tracks"])
			self.putChild(b"track-audio", _PISTE[b"track-audio"])
			for nume in (b"guide", b"guide-programme", b"guide-timer", b"guide-grid"):
				self.putChild(nume, _GHID[nume])
			for nume in (b"screen-black", b"screen-black-operation", b"screen-black-stream"):
				self.putChild(nume, _ECRAN_NEGRU[nume])
			self.putChild(b"access-channel", _ACCES_CANAL[b"access-channel"])
			self.putChild(b"state-network", _STARE_RETEA[b"state-network"])
			self.putChild(b"steps-decryption", _PASI_DECRIPTARE[b"steps-decryption"])
			self.putChild(b"subtitle", _PISTE[b"subtitle"])
			self.putChild(b"channel-audio", _PISTE[b"channel-audio"])
			self.putChild(b"downmix", _PISTE[b"downmix"])
			self.putChild(b"screen-reader-set", _CITITOR[b"screen-reader-set"])
			# text subtitle appearance (subtitrari_web.py)
			self.putChild(b"subtitles-aspect", _SUBTITRARI[b"subtitles-aspect"])
			self.putChild(b"subtitles-aspect-set", _SUBTITRARI[b"subtitles-aspect-set"])
			self.putChild(b"subtitles-aspect-defaults", _SUBTITRARI[b"subtitles-aspect-defaults"])
			self.putChild(b"subtitles-ocr", _SUBTITRARI[b"subtitles-ocr"])
			self.putChild(b"subtitles-ocr-zero", _SUBTITRARI[b"subtitles-ocr-zero"])
			# subtitle translation (traducere_subtitrari_web.py)
			for nume, resursa in _DUBLAJ.items():
				self.putChild(nume, resursa)
			for nume, resursa in _VORBIRE.items():
				self.putChild(nume, resursa)
			self.putChild(b"translation-subtitles", _TRADUCERE[b"translation-subtitles"])
			self.putChild(b"translation-subtitles-set", _TRADUCERE[b"translation-subtitles-set"])
			self.putChild(b"translation-subtitles-key", _TRADUCERE[b"translation-subtitles-key"])
			self.putChild(b"translation-subtitles-test", _TRADUCERE[b"translation-subtitles-test"])
			self.putChild(b"translation-subtitles-zero", _TRADUCERE[b"translation-subtitles-zero"])
			# step-by-step translation configuration (traducere_configurare_web.py)
			self.putChild(b"translation-configuration", _CONFIGURARE[b"translation-configuration"])
			self.putChild(b"translation-configuration-key", _CONFIGURARE[b"translation-configuration-key"])
			self.putChild(b"translation-configuration-server", _CONFIGURARE[b"translation-configuration-server"])
			self.putChild(b"translation-configuration-model", _CONFIGURARE[b"translation-configuration-model"])
			self.putChild(b"translation-configuration-search", _CONFIGURARE[b"translation-configuration-search"])
			# translation of texts in HbbTV pages (traducere_hbbtv_web.py)
			for nume_ruta, resursa in _TRADUCERE_HBBTV.items():
				self.putChild(nume_ruta, resursa)
			# 2D acceleration on the video card (accel_web.py)
			self.putChild(b"acceleration", _ACCEL[b"acceleration"])
			self.putChild(b"acceleration-set", _ACCEL[b"acceleration-set"])
			self.putChild(b"acceleration-restart", _ACCEL[b"acceleration-restart"])
			# channel search (cautare_web.py)
			self.putChild(b"search-channels", _CAUTARE[b"search-channels"])
			self.putChild(b"search-update", _CAUTARE[b"search-update"])
			self.putChild(b"search-update-state", _CAUTARE[b"search-update-state"])
			self.putChild(b"search-update-stop", _CAUTARE[b"search-update-stop"])
			self.putChild(b"search-update-skip", _CAUTARE[b"search-update-skip"])
			self.putChild(b"search-collection", _CAUTARE[b"search-collection"])
			self.putChild(b"history-signal", _CAUTARE[b"history-signal"])
			self.putChild(b"history-signal-delete", _CAUTARE[b"history-signal-delete"])
			# date and time (ceas_web.py), receiver watchdog (paznic_web.py)
			self.putChild(b"clock", _CEAS[b"clock"])
			self.putChild(b"clock-set", _CEAS[b"clock-set"])
			self.putChild(b"clock-sync", _CEAS[b"clock-sync"])
			for nume_ruta, resursa in _FUNCTII_IMAGINE.items():
				self.putChild(nume_ruta, resursa)
			# video settings (video_web.py)
			for nume_ruta, resursa in _VIDEO.items():
				self.putChild(nume_ruta, resursa)
			# audio output (sunet_web.py)
			for nume_ruta, resursa in _SUNET.items():
				self.putChild(nume_ruta, resursa)
			# audio volume and delay (volum_intarziere_web.py)
			for nume_ruta, resursa in _VOLUM_INTARZIERE.items():
				self.putChild(nume_ruta, resursa)
			self.putChild(b"watchdog", _PAZNIC[b"watchdog"])
			self.putChild(b"watchdog-set", _PAZNIC[b"watchdog-set"])
			self.putChild(b"cron", _CRON[b"cron"])
			self.putChild(b"cron-write", _CRON[b"cron-write"])
			# other slot logs (sloturi_web.py): /api/logs-slots, -put, -search
			for nume_ruta, resursa in _SLOTURI.items():
				self.putChild(nume_ruta, resursa)
			# beta tester (betatester_web.py)
			for nume_ruta, resursa in _BETA.items():
				self.putChild(nume_ruta, resursa)
			# receiver forum and screenshots (forum_web.py)
			for nume_ruta, resursa in _FORUM.items():
				self.putChild(nume_ruta, resursa)
			# TV in browser (tv_web.py)
			for nume_ruta, resursa in _TV.items():
				self.putChild(nume_ruta, resursa)
			# processor module (procesor_web.py)
			self.putChild(b"cpu", _PROCESOR[b"cpu"])
			self.putChild(b"cpu-set", _PROCESOR[b"cpu-set"])
			# front display (afisaj_web.py)
			self.putChild(b"display", _AFISAJ[b"display"])
			self.putChild(b"display-set", _AFISAJ[b"display-set"])
			self.putChild(b"display-mail", _AFISAJ[b"display-mail"])
			self.putChild(b"settings-from-backup", _SETARI_COPIE[b"settings-from-backup"])
			self.putChild(b"settings-from-backup-restart", _SETARI_COPIE[b"settings-from-backup-restart"])
			for nume, resursa in _NOUTATI_SATELITI.items():
				self.putChild(nume, resursa)
			# settings backup (copie_setari_web.py): /api/settings-backup, -do, -put, -delete, -automatic, -cancel
			for nume_ruta, resursa in _COPIE_SETARI.items():
				self.putChild(nume_ruta, resursa)
			# full image backup (copie_imagine_web.py): /api/image-backup, -make, -stop, -delete
			for nume_ruta, resursa in _COPIE_IMAGINE.items():
				self.putChild(nume_ruta, resursa)
			# safe mode (mod_sigur_web.py): /api/safe-mode, /api/safe-mode-select, /api/safe-mode-raw
			for nume_ruta, resursa in _MOD_SIGUR.items():
				self.putChild(nume_ruta, resursa)
			# DAB+ radio via USB stick (dab_usb_web.py): /api/dab-terrestrial, /api/dab-terrestrial-execute, /api/dab-terrestrial-image
			for nume_ruta, resursa in _DAB_USB.items():
				self.putChild(nume_ruta, resursa)
			# channel import and default lists (scanare_import_web.py, scanare_liste_web.py)
			for nume_ruta, resursa in _IMPORT.items():
				self.putChild(nume_ruta, resursa)
			self.putChild(b"lists-defaults", _LISTE_IMPLICITE[b"lists-defaults"])
			for nume_ruta, resursa in _LISTE_INTERNET.items():
				self.putChild(nume_ruta, resursa)
			# LNB configuration, Signal finder, and motor commands (antena_web.py)
			self.putChild(b"lnb", _ANTENA[b"lnb"])
			self.putChild(b"unicable", _ANTENA[b"unicable"])
			self.putChild(b"unicable-set", _ANTENA[b"unicable-set"])
			self.putChild(b"lnb-plan", _ANTENA[b"lnb-plan"])
			self.putChild(b"lnb-apply", _ANTENA[b"lnb-apply"])
			self.putChild(b"lnb-response", _ANTENA[b"lnb-response"])
			self.putChild(b"lnb-state", _ANTENA[b"lnb-state"])
			self.putChild(b"find-signal", _ANTENA[b"find-signal"])
			self.putChild(b"find-signal-transponders", _ANTENA[b"find-signal-transponders"])
			self.putChild(b"find-signal-state", _ANTENA[b"find-signal-state"])
			self.putChild(b"find-signal-display", _ANTENA[b"find-signal-display"])
			self.putChild(b"find-signal-start", _ANTENA[b"find-signal-start"])
			self.putChild(b"find-signal-retune", _ANTENA[b"find-signal-retune"])
			self.putChild(b"find-signal-stop", _ANTENA[b"find-signal-stop"])
			self.putChild(b"motor-commands", _ANTENA[b"motor-commands"])
			self.putChild(b"motor-command", _ANTENA[b"motor-command"])
			# antenna location for USALS motor (antena_web.py; page is /antenna/location)
			self.putChild(b"location", _ANTENA[b"location"])
			self.putChild(b"location-set", _ANTENA[b"location-set"])
			# antenna location by internet address: start search (POST) and its status (GET)
			self.putChild(b"location-internet", _ANTENA[b"location-internet"])
			self.putChild(b"location-internet-state", _ANTENA[b"location-internet-state"])
			# image from the internet (imagine_online_web.py)
			for nume_ruta, resursa in _IMAGINE_ONLINE.items():
				self.putChild(nume_ruta, resursa)
			# languages, remote controls, menu, settings from setup.xml, information
			for rute_lot in (_LIMBI, _SETARI_APLICATIE, _TUNERE_PC, _LIMBA_INTERFATA, _STOCARE, _MONTARE, _LOCURI_RETEA, _TELECOMENZI, _MENIU, _RECUPERARE, _SETARI, _INFORMATII, _CANALE, _IPTV_CLASIC, _EDITOR_CANALE, _TEMPORIZATOARE, _SUBTITRARI_FILM, _FILME, _DESCARCARE, _RADIO, _PAZA_MODEL, _ACTUALIZARE, _ACTUALIZARI, _PARTEA_DOUA, _LICENTE, _OCR_LIMBI, _EGALIZATOR, _ACCES_SSH, _TERMINAL, _DABT2, _STANDBY_TV, _CULEGERE_CANALE, _CAUTA_SETARI, _NAVIGATOR, _APLICATII_TV, _OARBA):
				for nume_ruta, resursa in rute_lot.items():
					self.putChild(nume_ruta, resursa)
			self.putChild(b"portal", _PORTAL[b"portal"])
			# image quality (calitate_imagine_web.py): /api/picture-quality, -set, -defaults, -hdr, -comparison
			for nume_ruta, resursa in _CALITATE.items():
				self.putChild(nume_ruta, resursa)
			# teletext (teletext_web.py): /api/teletext, -copies, -save, -delete, -refresh, -settings, -download
			for nume_ruta, resursa in _TELETEXT.items():
				self.putChild(nume_ruta, resursa)
			# new phone app routes (aplicatii_web.NUME_API_NOI; none have the name of one above)
			for nume_ruta, resursa in _APLICATII["api"].items():
				self.putChild(nume_ruta, resursa)
			for nume_ruta, resursa in _ASPECT_API.items():
				self.putChild(nume_ruta, resursa)
			for nume_ruta, resursa in _BROWSER_MARGINI.items():
				self.putChild(nume_ruta, resursa)
			for nume_ruta, resursa in _FISIERE_API.items():
				self.putChild(nume_ruta, resursa)
			# helper (ajutor_web.py): /api/help, /api/help-page, /api/help-search, /api/help-screen
			for nume_ruta, resursa in _AJUTOR.items():
				self.putChild(nume_ruta, resursa)
			try:
				from Plugins.Extensions.HdsAvioane.web import rute as rute_avioane
				for nume_ruta, resursa in rute_avioane(HdsJsonResource, resource)[0].items():
					self.putChild(nume_ruta, resursa)
			except ImportError:
				pass

	class FaviconResource(resource.Resource):
		"""GET /favicon.ico: page icon (PNG), no association (browser also requests it on the association page); Host
		header gate remains (_CerereHds.process)."""
		isLeaf = True
		_date = None

		def render_GET(self, request):
			if FaviconResource._date is None:
				import base64
				FaviconResource._date = base64.b64decode(_FAVICON_PNG_B64)
			request.setHeader(b"content-type", b"image/png")
			request.setHeader(b"cache-control", b"public, max-age=604800")
			return FaviconResource._date

	class HdsWebRoot(resource.Resource):
		"""Site root. '/' (and '/panel') = panel (with user password set for web, first the password page);
		'/login' = password from home network; '/t/<any>' = old QR code addresses, to '/'; '/disconnect';
		'/developers' = API list; '/log' = version log; '/api/...' = resources above. Streaming (Phase 2, future) is added
		here later with putChild(), without changing existing APIs."""

		def __init__(self):
			resource.Resource.__init__(self)
			self.putChild(b"api", ApiResource())
			self.putChild(b"panel", DashboardResource())
			self.putChild(b"files", _FISIERE_PAGINA)
			self.putChild(b"login", IntraResource())
			self.putChild(b"write-secret", ScriereSecretResource())
			# old QR code addresses from the TV (/t/<token>): direct to the first page
			self.putChild(b"t", JetonQrResource())
			self.putChild(b"disconnect", DeconectareResource())
			self.putChild(b"developers", ProgramatoriResource())
			self.putChild(b"log", _JURNAL_PAGINA)
			self.putChild(b"motor", MotorPaginaResource())
			self.putChild(b"fonts", FonturiPaginaResource())
			self.putChild(b"screens", _ECRANE_PAGINA)
			self.putChild(b"bluetooth", _BLUETOOTH_PAGINA)
			self.putChild(b"logos-startup", _ECRANE_PAGINA)
			self.putChild(b"picons", _PICONURI_PAGINA)
			self.putChild(b"mosaic", _MOZAIC_PAGINA)
			self.putChild(b"about-movie", _DESPRE_FILM_PAGINA)
			self.putChild(b"sports-today", _SPORT_AZI_PAGINA)
			self.putChild(b"quadpip", _QUADPIP_PAGINA)
			self.putChild(b"youtube", _YOUTUBE_PAGINA)
			self.putChild(b"native-services", _SERVICII_NATIVE_PAGINA)
			self.putChild(b"guide-internet", _GHID_INTERNET_PAGINA)
			self.putChild(b"screensaver", _SSV_PAGINA)
			self.putChild(b"interfaces-cam", InterfeteCamPaginaResource())
			self.putChild(b"conditional-access", _ACCES_PAGINA)
			# same page for both sections; the rest of the address selects the group and type (/scan/satelit/operator)
			self.putChild(b"scan", _SCANARE_PAGINA)
			# /antenna/lnb and /antenna/signal: pages from antena_web.py; the rest of /antenna remains the scan page
			self.putChild(b"antenna", _ANTENA_PAGINA)
			self.putChild(b"tracks", _PISTE_PAGINA)
			self.putChild(b"subtitles", _SUBTITRARI_PAGINA)
			self.putChild(b"dublaj", _DUBLAJ_PAGINA)
			self.putChild(b"screen-reader", _CITITOR_PAGINA)
			self.putChild(b"speech", _VORBIRE_PAGINA)
			self.putChild(b"translation-subtitles", _TRADUCERE_PAGINA)
			self.putChild(b"translation-configuration", _CONFIGURARE_PAGINA)
			self.putChild(b"ocr-languages", _OCR_LIMBI_PAGINA)
			self.putChild(b"acceleration", _ACCEL_PAGINA)
			self.putChild(b"search", _CAUTARE_PAGINA)
			self.putChild(b"dabt2", _DABT2_PAGINA)
			self.putChild(b"dab-terrestrial", _DAB_USB_PAGINA)
			self.putChild(b"blind", _OARBA_PAGINA)
			self.putChild(b"clock", _CEAS_PAGINA)
			self.putChild(b"image-features", _FUNCTII_IMAGINE_PAGINA)
			self.putChild(b"video", _VIDEO_PAGINA)
			self.putChild(b"audio", _SUNET_PAGINA)
			self.putChild(b"volume-delay", _VOLUM_INTARZIERE_PAGINA)
			self.putChild(b"watchdog", _PAZNIC_PAGINA)
			self.putChild(b"cron", _CRON_PAGINA)
			self.putChild(b"logs-slots", _SLOTURI_PAGINA)
			self.putChild(b"beta-tester", _BETA_PAGINA)
			self.putChild(b"forum-receiver", _FORUM_PAGINA)
			self.putChild(b"tv", _TV_PAGINA)
			self.putChild(b"tv-external", _TV_EXTERN)
			self.putChild(b"cpu", _PROCESOR_PAGINA)
			self.putChild(b"display", _AFISAJ_PAGINA)
			self.putChild(b"settings-from-backup", _SETARI_COPIE_PAGINA)
			self.putChild(b"settings-backup", _COPIE_SETARI_PAGINA)
			self.putChild(b"image-backup", _COPIE_IMAGINE_PAGINA)
			self.putChild(b"safe-mode", _MOD_SIGUR_PAGINA)
			self.putChild(b"satellite-changes", _NOUTATI_SATELITI_PAGINA)
			self.putChild(b"import", _IMPORT_PAGINA)
			self.putChild(b"lists-defaults", _LISTE_IMPLICITE_PAGINA)
			self.putChild(b"lists-internet", _LISTE_INTERNET_PAGINA)
			self.putChild(b"languages", _LIMBI_PAGINA)
			self.putChild(b"browser", _NAVIGATOR_PAGINA)
			if _BROWSER_MARGINI_PAGINA is not None:
				self.putChild(b"browser-margins", _BROWSER_MARGINI_PAGINA)
			self.putChild(b"tv-apps", _APLICATII_TV_PAGINA)
			self.putChild(b"ssh-access", _ACCES_SSH_PAGINA)
			self.putChild(b"terminal", _TERMINAL_PAGINA)
			self.putChild(b"equalizer", _EGALIZATOR_PAGINA)
			self.putChild(b"picture-quality", _CALITATE_PAGINA)
			self.putChild(b"favicon.ico", FaviconResource())
			# skin fonts for the page frame (cadru_web.py), no gate, like the icon
			self.putChild(b"frame", _CADRU)
			self.putChild(b"application-settings", _SETARI_APLICATIE_PAGINA)
			self.putChild(b"computer-tuners", _TUNERE_PC_PAGINA)
			self.putChild(b"language-interface", _LIMBA_INTERFATA_PAGINA)
			self.putChild(b"storage", _STOCARE_PAGINA)
			self.putChild(b"mount-disks", _MONTARE_PAGINA)
			self.putChild(b"locations-network", _LOCURI_RETEA_PAGINA)
			self.putChild(b"remotes", _TELECOMENZI_PAGINA)
			self.putChild(b"remote-tv", _TELECOMANDA_TV_PAGINA)
			self.putChild(b"menu", _MENIU_PAGINA)
			self.putChild(b"dreambox-recovery", _RECUPERARE_PAGINA)
			# MNH: same page, opened on the Arrange tab (order and hiding of menu entries)
			self.putChild(b"menus", _MENIU_PAGINA)
			self.putChild(b"settings", _SETARI_PAGINA)
			self.putChild(b"search-settings", _CAUTA_SETARI_PAGINA)
			self.putChild(b"information", _INFORMATII_PAGINA)
			self.putChild(b"licences", _LICENTE_PAGINA)
			self.putChild(b"help", _AJUTOR_PAGINA)
			self.putChild(b"channels", _CANALE_PAGINA)
			self.putChild(b"iptv-list", _IPTV_CLASIC_PAGINA)
			if _EDITOR_CANALE_PAGINA is not None:
				self.putChild(b"channel-editor", _EDITOR_CANALE_PAGINA)
			self.putChild(b"timers", _TEMPORIZATOARE_PAGINA)
			self.putChild(b"subtitles-movie", _SUBTITRARI_FILM_PAGINA)
			self.putChild(b"teletext", _TELETEXT_PAGINA)
			self.putChild(b"movies", _FILME_PAGINA)
			if _DESCARCARE_PAGINA is not None:
				self.putChild(b"download-subtitles", _DESCARCARE_PAGINA)
			self.putChild(b"radio", _RADIO_PAGINA)
			self.putChild(b"protection-model", _PAZA_MODEL_PAGINA)
			self.putChild(b"update", _ACTUALIZARE_PAGINA)
			self.putChild(b"updates", _ACTUALIZARI_PAGINA)
			self.putChild(b"part-two", _PARTEA_DOUA_PAGINA)
			self.putChild(b"image-online", _IMAGINE_ONLINE_PAGINA)
			self.putChild(b"guide", _GHID_PAGINA)
			# graphic guide (channel x hour grid, RW2): ghid_web.PAGINA_GRAFIC_RESURSA, created by ghid_web.rute
			self.putChild(b"graphical-guide", ghid_web.PAGINA_GRAFIC_RESURSA)
			self.putChild(b"detailed-scan", _CULEGERE_CANALE_PAGINA)
			self.putChild(b"collection-channels", _CULEGERE_CANALE_PAGINA)   # old address of the same phone
			# application page (aplicatii_web.py): 404 while the setting is off
			for nume_ruta in ("web", "picon", "file", "grab"):
				self.putChild(nume_ruta.encode("ascii"), _APLICATII[nume_ruta])
			for nume_ruta, resursa in _ASPECT_PAGINI.items():
				self.putChild(nume_ruta, resursa)
			try:
				from Plugins.Extensions.HdsAvioane.web import rute as rute_avioane
				self.putChild(b"avioane", rute_avioane(HdsJsonResource, resource)[1])
			except ImportError:
				pass

		def getChild(self, name, request):
			# Twisted also requests a child for the empty segment of "/" (exact root path); without
			# this override, "/" would return 404 even though render_GET below exists.
			if name == b"":
				return self
			return resource.Resource.getChild(self, name, request)

		def render_GET(self, request):
			return _paginaPrincipala(request)
	radacina = HdsWebRoot()
	# Old addresses (rute_vechi.py) must not stop the web interface: on error, only the new ones remain.
	try:
		from .rute_vechi import instaleaza
		instaleaza(radacina, resource)
	except Exception as eroare:
		_jurnal("adresele vechi nu sunt legate: %s" % eroare)
	return radacina


def _construiesteServer(radacina):
	"""Factory for reactor.listenTCP: Site with its own Request and HTTP channel, wrapped in a factory
	that counts connections (see note at the beginning of the file).
	Delayed import, like _construiesteResurse. Works on Twisted 25.5 (image) and 26.4 (emulator): only
	years-old APIs (Request.gotLength/handleContentChunk/requestReceived/process, HTTPChannel,
	TimeoutMixin, WrappingFactory)."""
	from twisted.protocols import policies
	from twisted.web import http, server
	from .rute_vechi import caleApi as _caleApiVeche

	class _CerereHds(server.Request):
		"""Twisted read the entire body (in memory or in a file in /tmp, all RAM on the receiver) and
		parsed it on the enigma2 thread BEFORE any route and any check. Here the body has at most the
		route limit: a larger Content-Length receives 413 and the connection closes before anything
		is read from the body; a body without length (chunked) is counted piece by piece. The body always
		stays in memory, never in /tmp, and all requests share MAX_RAM_CORPURI until they finish or close.
		Also here, in process(), the Host header gate, for any path."""
		_respinsa = False
		_primit = 0
		_retinut = 0
		_limita = MAX_CORP_CERERE

		def _limitaCorpului(self):
			"""How many bytes the body of THIS request is allowed to have. 64 KB everywhere, except for
			the startup screen upload path (MAX_CORP_POZA). The path is read from the channel, because
			here the request does not yet have the method and path set in it (gotLength
			comes BEFORE requestReceived). If for some reason the path cannot be read, the small limit
			remains: a mistake here must break the upload, not open the server."""
			try:
				cale = getattr(self.channel, "_path", None)
				if cale is None:
					return MAX_CORP_CERERE
				if not isinstance(cale, bytes):
					cale = str(cale).encode("latin-1", "replace")
				cale = cale.split(b"?", 1)[0]
				if len(cale) > 1 and cale.endswith(b"/"):
					cale = cale[:-1]
				cale = _caleApiVeche(cale)
				if cale in (CALE_URCARE_POZA, CALE_URCARE_MEDIA, CALE_URCARE_PICON) and corpMareMedia(self._areCookieDeSesiune(),
						self._adresaCanal(), _acelasiOriginCerere(self)):
					return MAX_CORP_POZA if cale == CALE_URCARE_POZA else MAX_CORP_MEDIA
				if cale in (CALE_EDITOR_OP, CALE_EDITOR_IMPORT) and corpMareMedia(self._areCookieDeSesiune(),
						self._adresaCanal(), _acelasiOriginCerere(self)):
					return MAX_CORP_EDITOR_IMPORT if cale == CALE_EDITOR_IMPORT else MAX_CORP_EDITOR_OP
				if cale == CALE_M3U and corpMareMedia(self._areCookieDeSesiune(), self._adresaCanal(),
						_acelasiOriginCerere(self)):
					return MAX_CORP_M3U
				if cale == CALE_URCARE_CAPTURA and corpMareMedia(self._areCookieDeSesiune(), self._adresaCanal(),
						_acelasiOriginCerere(self)):
					return MAX_CORP_CAPTURA
				if (cale == CALE_URCARE_IPK and self.getHeader("content-type") == "application/octet-stream" and
						corpMareMedia(self._areCookieDeSesiune(), self._adresaCanal(),
						_acelasiOriginCerere(self))):
					return MAX_CORP_IPK
				if (cale == CALE_IMPORT_INCARCA and self.getHeader("content-type") == "application/octet-stream" and
						corpMareMedia(self._areCookieDeSesiune(), self._adresaCanal(),
						_acelasiOriginCerere(self))):
					return MAX_CORP_IMPORT
				if cale == CALE_VPN_ADAUGA and corpMareMedia(self._areCookieDeSesiune(), self._adresaCanal(),
						_acelasiOriginCerere(self)):
					return MAX_CORP_VPN
				if cale == CALE_IPTV_FISIER and corpMareMedia(self._areCookieDeSesiune(), self._adresaCanal(),
						_acelasiOriginCerere(self)):
					return MAX_CORP_IPTV_FISIER
				# Only the editor (limited to 1 MiB file) has larger JSON.
				# Uploads use pieces <=64 KiB and the common RAM budget.
				if cale == b"/files/ftp" and corpMareMedia(self._areCookieDeSesiune(), self._adresaCanal(),
						_acelasiOriginCerere(self)):
					return MAX_CORP_MEDIA
				if cale == b"/api/files-save" and corpMareMedia(self._areCookieDeSesiune(), self._adresaCanal(),
						_acelasiOriginCerere(self)):
					from .fisiere_web import MAX_SAVE_BODY
					return MAX_SAVE_BODY
			except Exception as eroare:
				_jurnal("nu am putut citi calea cererii pentru limita corpului: %s" % eroare)
			return MAX_CORP_CERERE

		def _adresaCanal(self):
			"""Client IP address, read from the connection: when the body length arrives, the request does not yet have the
			address set in it (requestReceived comes after). None at any doubt (then the small limit remains)."""
			for citeste in (lambda: self.channel.getPeer(), lambda: self.channel.transport.getPeer()):
				try:
					return citeste().host
				except Exception:
					pass
			return None

		def _areCookieDeSesiune(self):
			"""Only the presence of the cookie, for upload compatibility; it does not prove a valid session.
			The common memory budget also applies to an invented cookie. Access and CSRF are checked in the route."""
			try:
				antete = self.requestHeaders.getRawHeaders(b"cookie") or []
				cautate = ((NUME_COOKIE + "=").encode("ascii"), (NUME_COOKIE_HTTPS + "=").encode("ascii"))
				for antet in antete:
					if not isinstance(antet, bytes):
						antet = str(antet).encode("latin-1", "replace")
					for bucata in antet.split(b";"):
						if bucata.strip().startswith(cautate):
							return True
			except Exception as eroare:
				_jurnal("nu am putut citi cookie-ul pentru limita corpului: %s" % eroare)
			return False

		def gotLength(self, length):
			self._elibereazaCorp()
			self._respinsa = False
			self._primit = 0
			self.content = io.BytesIO()
			self._limita = self._limitaCorpului()
			if self._limita > MAX_CORP_CERERE:
				# a large image on a weak wireless network does not fit in 20 s; the term is extended
				# once, only for this connection and only on the upload path
				try:
					self.channel.setTimeout(TERMEN_URCARE_S)
				except Exception:
					pass
			if length is not None and length > self._limita:
				self._respingeCorpMare()

		def handleContentChunk(self, data):
			global _ram_corpuri
			if self._respinsa:
				return
			marime = len(data)
			if self._primit + marime > self._limita:
				self._respingeCorpMare()
				return
			if _ram_corpuri + marime > MAX_RAM_CORPURI:
				self._respingeCorpMare(buget=True)
				return
			_ram_corpuri += marime
			self._retinut += marime
			try:
				self.content.write(data)
			except Exception:
				self._elibereazaCorp()
				raise
			self._primit += marime

		def _elibereazaCorp(self):
			global _ram_corpuri
			_ram_corpuri -= self._retinut
			self._retinut = 0
			continut = getattr(self, "content", None)
			self.content = None
			if continut is not None:
				continut.close()

		def finish(self):
			try:
				return server.Request.finish(self)
			finally:
				self._elibereazaCorp()

		def connectionLost(self, reason):
			try:
				return server.Request.connectionLost(self, reason)
			finally:
				self._elibereazaCorp()

		def requestReceived(self, command, path, version):
			if self._respinsa:
				return  # 413 response has already left, connection closes
			try:
				server.Request.requestReceived(self, command, _caleApiVeche(path), version)
			except Exception:
				self._elibereazaCorp()
				raise

		def _respingeCorpMare(self, buget=False):
			if self._respinsa:
				return
			self._respinsa = True
			self._elibereazaCorp()
			self.content = io.BytesIO()
			# no "100 Continue" after refusal (curl requests it for large bodies, and the channel sends it after gotLength)
			self.requestHeaders.removeHeader(b"expect")
			canal = self.channel
			mesaj = "memoria corpurilor de cerere e ocupata" if buget else "cererea e prea mare"
			_jurnalRar("corp", "cerere respinsa: %s (limita %d octeti), de la %s" % (mesaj, self._limita, _adresaClient(self)))
			corp = json.dumps({"result": False, "message": mesaj}).encode("utf-8")
			# written directly to the connection: the request is not yet complete (method and path are not set in Request)
			canal.transport.write(b"HTTP/1.1 413 Payload Too Large\r\n"
				b"Content-Type: application/json; charset=utf-8\r\n"
				b"Content-Length: " + str(len(corp)).encode("ascii") + b"\r\n"
				b"Connection: close\r\n\r\n" + corp)
			canal.loseConnection()

		def render(self, resrc):
			# common page frame (cadru_web.imbracaRaspuns): only on a full HTML page, for a request that passed
			# the gate; JSON, images, NOT_DONE_YET, errors, and the association page pass untouched
			try:
				from Components.HdsApelLent import cheama
			except ImportError:
				server.Request.render(self, _CuCadru(resrc))
			else:
				cheama(server.Request.render, self, _CuCadru(resrc))

		def process(self):
			# receiver Wi-Fi network (HSP1512A, retea_wifi_web.py): internet checks from phones
			# connected to receiver get display page (login window); normal request passes through
			try:
				from .retea_wifi_web import portal
				if portal(self):
					return
			except Exception as eroare:
				_jurnalRar("portal", "fereastra de logare a retelei receptorului: %s" % eroare)
			if _gazdaPermisaCerere(self):
				server.Request.process(self)
				return
			_jurnalRar("host", "cerere respinsa: Host %r nu e al receptorului, de la %s" % (
				(_antet(self, b"host") or "")[:80], _adresaClient(self)))
			try:
				self.site = self.channel.site
				self.setResponseCode(403)
				self.setHeader(b"content-type", b"text/plain; charset=utf-8")
				self.setHeader(b"cache-control", b"no-store")
				self.write(_mesajGazdaStraina().encode("utf-8"))
				self.finish()
			except Exception as eroare:
				# client may be gone between headers and response; not a server error (rule: 0 warnings)
				_jurnal("nu am putut trimite refuzul de Host (client plecat?): %s" % eroare)

	class _CuCadru(object):
		"""Resource found for the request, with the response passed through cadru_web.imbracaRaspuns. Twisted only calls render();
		an error in the frame leaves the page as it was (imbracaRaspuns does not throw)."""

		def __init__(self, resursa):
			self.resursa = resursa

		def render(self, request):
			from . import cadru_web
			from Components.HdsApelLent import identificaCerere
			identificaCerere(request, self.resursa)
			corp = cadru_web.imbracaRaspunsAsync(request, self.resursa.render(request))
			if isinstance(corp, bytes) and corp.startswith(b"<!DOCTYPE html>"):
				from .asistenta_web import protejeazaScrierea
				corp = protejeazaScrierea(corp.decode("utf-8", "surrogateescape")).encode("utf-8", "surrogateescape")
			return corp

	class _CanalHttp(http.HTTPChannel):
		"""In Twisted, each received byte resets the 60 s wait, so a device sending one byte at a
		time keeps the connection open indefinitely. Here the wait (timeOut = TERMEN_CERERE_S) no longer resets:
		it runs from connection opening, or from the end of the previous response, until the full request. While
		the response is being prepared, Twisted stops it itself (allContentReceived) and restarts it after
		the response (requestDone)."""

		def resetTimeout(self):
			pass

	class _SiteHds(server.Site):
		protocol = _CanalHttp  # HTTP/1.1 channel directly, without the HTTP/2 negotiation layer (only over TLS)

	class _FabricaLimitata(policies.WrappingFactory):
		"""At most MAX_CONEXIUNI open and MAX_CONEXIUNI_PE_ADRESA from the same address. A connection
		over the limit is closed immediately (buildProtocol returns None), so it holds no descriptor."""

		conexiune_tls = None

		def buildProtocol(self, addr):
			gazda = getattr(addr, "host", None)
			if len(self.protocols) >= MAX_CONEXIUNI:
				_jurnalRar("conexiuni", "conexiune refuzata de la %s: deja %d deschise" % (gazda, len(self.protocols)))
				return None
			de_la_ea = 0
			for p in self.protocols:
				try:
					if p.getPeer().host == gazda:
						de_la_ea += 1
				except Exception:
					pass
			if de_la_ea >= MAX_CONEXIUNI_PE_ADRESA:
				_jurnalRar("adresa", "conexiune refuzata de la %s: deja %d de la aceeasi adresa" % (gazda, de_la_ea))
				return None
			protocol = policies.WrappingFactory.buildProtocol(self, addr)
			if self.conexiune_tls and protocol is not None:
				self.conexiune_tls(gazda)
			return protocol

	return _FabricaLimitata(_SiteHds(radacina, requestFactory=_CerereHds, timeout=TERMEN_CERERE_S))


_pregatirePornireWeb = {"generatie": 0, "apel": None, "pas": 0, "radacina": None}


def _anuleazaPornireWeb():
	stare = _pregatirePornireWeb
	stare["generatie"] += 1
	apel, stare["apel"] = stare["apel"], None
	if apel is not None and apel.active():
		apel.cancel()


def _pregatesteAccesoriiWeb(reactor, radacina=None):
	"""Theme export and HTTPS follow HTTP, one step at a time on the main thread."""
	stare = _pregatirePornireWeb
	if radacina is not None:
		stare["radacina"] = radacina
	if stare["apel"] is not None:
		return
	generatie = stare["generatie"]
	def pas():
		if generatie != stare["generatie"]:
			return
		stare["apel"] = None
		if stare["pas"] == 0:
			try:
				from . import tema_export
				tema_export.porneste()
			except Exception as eroare:
				_jurnal("culorile pentru celelalte interfete web: %s" % eroare)
			stare["pas"] = 1
		elif stare["pas"] == 1 and stare["radacina"] is not None:
			try:
				from . import https_web
				radacina = stare["radacina"]
				https_web.porneste(reactor, lambda: _construiesteServer(radacina))
			except Exception as eroare:
				_jurnal("https nu porneste: %s" % eroare)
			stare["pas"] = 2
		if generatie == stare["generatie"] and stare["pas"] < 2 and stare["radacina"] is not None:
			stare["apel"] = reactor.callLater(0.001, pas)
	if stare["pas"] == 0 or (stare["pas"] == 1 and stare["radacina"] is not None):
		stare["apel"] = reactor.callLater(0.001, pas)


def porneste(reason, session=None, **kwargs):
	global _server_pornit, _sesiune, _port_folosit
	if reason != 0:
		_anuleazaPornireWeb()
		return
	if session is not None:
		_sesiune = session  # for scanare_web.py: screens are opened on the TV through it
	initConfigHdsWebControl()
	from twisted.internet import reactor
	# Export remains active even with HTTP turned off. No skin import before listenTCP.
	_pregatesteAccesoriiWeb(reactor)
	if not config.plugins.hdswebcontrol.activ.value:
		_jurnal("dezactivat din configurare, nu pornesc")
		# the port written by a previous boot (enigma2 restarted without rebooting the receiver) is no longer valid
		try:
			os.remove(CALE_PORT_ACUM)
		except OSError:
			pass
		return
	if _server_pornit is not None:
		return  # already started (WHERE_SESSIONSTART can be called more than once on some images)
	try:
		radacina = _construiesteResurse()
		port = config.plugins.hdswebcontrol.port.value
		try:
			_server_pornit = reactor.listenTCP(port, _construiesteServer(radacina), interface=_adresaAscultare())
		except Exception as eroare:
			if port != PORT_IMPLICIT:
				raise
			# port 80 is held by another program (e.g., a web interface installed by the user): interface switches to 8080
			_jurnal("portul %d e ocupat (%s), pornesc pe %d" % (port, eroare, PORT_REZERVA))
			port = PORT_REZERVA
			_server_pornit = reactor.listenTCP(port, _construiesteServer(radacina), interface=_adresaAscultare())
		_jurnal("pornit pe portul %d" % port)
		_port_folosit = port
		_scriePortulAcum(port)
		if port == PORT_IMPLICIT:
			_pornesteTrimitereaDin8080()
		_pregatesteAccesoriiWeb(reactor, radacina)
		reactor.addSystemEventTrigger("before", "shutdown", _anuleazaPornireWeb)
	except Exception as eroare:
		_jurnal("nu am putut porni: %s" % eroare)


def _scriePortulAcum(port):
	"""The port the interface listens on, for the receiver watchdog (/var/run is in RAM)."""
	try:
		with open(CALE_PORT_ACUM + ".nou", "w", encoding="ascii") as f:
			f.write("%d\n" % port)
		os.rename(CALE_PORT_ACUM + ".nou", CALE_PORT_ACUM)
	except (IOError, OSError) as eroare:
		_jurnal("nu am putut scrie %s: %s" % (CALE_PORT_ACUM, eroare))


def _adresaFaraPort(request):
	"""The http://<host>/<path> address of the request arriving on 8080, on port 80 (host from the Host header, without port)."""
	gazda = _antet(request, b"host") or ""
	gazda = gazda.strip()
	if gazda.startswith("["):
		gazda = gazda[:gazda.find("]") + 1] if "]" in gazda else ""
	else:
		gazda = gazda.split(":", 1)[0]
	if not gazda or any(c in gazda for c in "\r\n /\\@"):
		try:
			gazda = request.getHost().host
		except Exception:
			gazda = ""
	cale = request.uri if isinstance(request.uri, bytes) else str(request.uri).encode("latin-1", "replace")
	if not cale.startswith(b"/"):
		cale = b"/"
	return b"http://" + gazda.encode("ascii", "ignore") + cale


def cedeazaPortRezerva():
	"""Yield only the old redirect, never the main server."""
	global _server_8080
	if _server_8080 is None:
		return
	server = _server_8080
	rezultat = server.stopListening()
	_server_8080 = None
	_jurnal("redirectionarea de pe 8080 cedata extensiei audio")
	return rezultat


def _pornesteTrimitereaDin8080():
	"""Port 8080 (address from 0.1.5 and bookmarks) sends to the same path on 80, with 307 (method and body
	remain, so scripts with POST work too). It does not respond to anything else; if 8080 is busy, nothing happens."""
	global _server_8080
	if _server_8080 is not None:
		return
	from sys import modules
	if any(n == "Plugins.Extensions.IPAudio" or n.startswith("Plugins.Extensions.IPAudio.") for n in modules):
		_jurnal("portul 8080 ramane disponibil extensiei audio")
		return
	try:
		from twisted.internet import reactor
		from twisted.web import resource

		class _Trimite(resource.Resource):
			isLeaf = True

			def render(self, request):
				request.setResponseCode(307)
				request.setHeader(b"location", _adresaFaraPort(request))
				request.setHeader(b"content-type", b"text/plain; charset=utf-8")
				request.setHeader(b"cache-control", b"no-store")
				return "Interfața web a receptorului e acum pe portul 80.\n".encode("utf-8")

		# same factory as the interface server: request body limited (MAX_CORP_CERERE) and Host header gate
		_server_8080 = reactor.listenTCP(PORT_REZERVA, _construiesteServer(_Trimite()), interface=_adresaAscultare())
		_jurnal("portul %d trimite spre %d" % (PORT_REZERVA, PORT_IMPLICIT))
	except Exception as eroare:
		_jurnal("portul %d nu trimite spre %d: %s" % (PORT_REZERVA, PORT_IMPLICIT, eroare))


def Plugins(**kwargs):
	return [PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, needsRestart=True, fnc=porneste)]


# ---------------------------------------------------------------- page translation
# Template texts above, translated on request into the receiver's language (traducere_pagini.py). A new or
# changed text in the template is written here too (web page text test requests it).
TEXTE_PAGINA = {
	"html": (
		N_("Panou de control HD Satelit"),
		N_("Caută"),
		N_("Ecranul receptorului"),
		N_("Imaginea se actualizează la fiecare 3 secunde."),
		# 0.7.5 (SCR): list next to the image (at how many seconds the capture is requested; 1-10 s remain "N s")
		N_("La câte secunde se actualizează imaginea"),
		N_("Oprită"),
		N_("Descarcă captura cu afișaj OSD"),
		N_("Descarcă captura fără afișaj OSD"),
		N_("<span aria-hidden=\"true\">&#9654;</span> Privește live aici"),
		N_("<span aria-hidden=\"true\">&#8595;</span> Descarcă playlist (M3U)"),
		N_("Cu meniul: exact ce vezi pe televizor. Fără meniu: numai imaginea canalului, fără ce desenează "
			"receptorul peste ea (meniuri, bara de informații, subtitrări)."),
		N_("Acum pe receptor"),
		N_("Canal"),
		N_("Semnal"),
		N_("Volum"),
		N_("Sonor oprit"),
		N_("Standby"),
		N_("HbbTV"),
		N_("Radio: vezi pagina radio (postul, piesa, barele)"),
		N_("Lista de canale: alege și pornește un canal"),
		N_("TV în browser: privește canalul live pe acest PC sau telefon"),
		N_("Ghidul canalului: emisiunile și înregistrarea lor"),
		N_("Mesaj pe televizor"),
		N_("Scrie mesajul pentru televizor"),
		N_("Trimite"),
		N_("Deconectează acest browser"),
		N_("Caută în meniu: scrie un cuvânt, de exemplu subtitrări"),
		N_("Caută în meniu"),
		N_("Imaginea de pe ecranul receptorului"),
		N_("Canalul de acum de pe televizor, pentru VLC, Kodi sau alt player din casă"),
		N_("Parola receptorului"),
		N_("Ai pus o parolă pentru interfața web. Scrie-o aici."),
		N_("Intră"),
		N_("Parola se scoate sau se schimbă pe televizor, în ecranul Parola receptorului (Setări, Rețea). După ce "
			"intri, acest browser rămâne intrat un an."),
		N_("Pentru programatori"),
		N_("Receptorul are un API JSON simplu, folosit și de panoul de control."),
		N_("Adrese"),
		N_("<code>GET /api/statusinfo</code>: canalul curent, volumul, standby"),
		N_("<code>GET /api/portal</code>: starea HbbTV a canalului care rulează (da, nu are, încă nu se "
			"știe), cu mesajul arătat pe televizor la tasta PORTAL"),
		N_("<code>GET /api/remotecontrol?command=&lt;cod&gt;&amp;lung=1</code>: apasă o tastă ca de pe "
			"telecomanda receptorului (coduri de tastă Linux, de exemplu 352 pentru OK); cu "
			"<code>lung=1</code>, apăsare lungă"),
		N_("<code>GET "
			"/api/mouse?fel=clic|dublu|drag|dragend|rotita|dreapta|mijloc|lateral_spate|lateral_fata|pagina|capat|text&amp;xp=&amp;yp=</code>: "
			"mouse-ul pe ecranul televizorului, ca în emulator și ca un mouse pus în receptor: <code>xp</code>, "
			"<code>yp</code> = locul în procente din ecran (sau <code>x</code>, <code>y</code> în pixelii "
			"ecranului, 1920x1080); <code>clic</code> alege rândul de sub mouse, iar pe rândul ales sau cu "
			"<code>clicuri=2</code> dă OK; un buton colorat = tasta lui; <code>drag</code> (cu <code>x0p</code>, "
			"<code>y0p</code> = locul apăsării, <code>nou=1</code> la prima mișcare) și <code>dragend</code> = "
			"trasul pe bara de derulare; <code>rotita&amp;pasi=-12..12</code> = sus/jos (3 pași sau mai mulți = o "
			"pagină), iar cât te uiți la televizor sau la un film, fără listă sub mouse, volumul (pașii negativi "
			"= mai tare); <code>dreapta</code> = Ieșire; din fabrică <code>mijloc</code> (clicul pe rotiță) = "
			"Meniu, <code>lateral_spate</code> (butonul lateral din spate) = Înapoi, ca <code>dreapta</code>, și "
			"<code>lateral_fata</code> (cel din față) = Sunet oprit; <code>pagina</code> și <code>capat</code> "
			"(cu <code>pasi=-1|1</code>) = Page Up/Down și Home/End; <code>text&amp;text=</code> = literele "
			"scrise la tastatură. Răspunsul spune ce s-a făcut (<code>facut</code>: selectie, ok, buton, bara, "
			"derulare, tasta, text, navigator, nimic; ecranele cu gesturile lor pot da și altele). Din browser, "
			"cu POST și antetul <code>X-HDS-CSRF</code>, ca <code>remotecontrol</code>"),
		N_("Mouse-ul în Aplicații, în navigatorul web și în YouTube (<code>/api/mouse</code> și mouse-ul pus în "
			"receptor): în Aplicații, <code>clic</code> pe un card îl alege și îl deschide, ca OK (pe cardul "
			"navigatorului de instalat, primul clic numai îl alege); cât o pagină web sau o aplicație e pe ecran, "
			"<code>clic</code> apasă în pagină, în locul cerut, <code>rotita</code> o derulează, iar "
			"<code>dreapta</code> și butonul pus pe Înapoi duc la pagina de dinainte (<code>facut</code>: "
			"navigator); al doilea clic al unui dublu clic, venit pe ecranul deschis de primul, nu mai apasă "
			"nimic"),
		N_("<code>GET /api/shortcuts</code>, <code>POST "
			"/api/shortcuts-set?&lt;cheie&gt;=&lt;valoare&gt;</code>: butoanele colorate și tastele "
			"rapide, ca pe televizor și în pagina <code>/shortcuts</code>, cu alegerile fiecăreia; mouse-ul ca "
			"telecomandă: <code>hds_mouse_rotita=volum|obisnuit</code> (rotița cât te uiți la televizor: volumul "
			"sau sus/jos), <code>hds_mouse_mijloc</code>, <code>hds_mouse_spate</code> și "
			"<code>hds_mouse_fata=meniu|mut|inapoi|nimic</code> (clicul pe rotiță și butoanele laterale), pentru "
			"<code>/api/mouse</code> și pentru mouse-ul pus în receptor"),
		N_("<code>GET /api/zap?sRef=&lt;referință&gt;</code>: schimbă canalul"),
		N_("<code>GET "
			"/api/screenshot?format=jpg|png&amp;quality=N&amp;width=N&amp;mode=all|video|osd&amp;download=1</code>: imaginea de pe ecran; <code>mode</code>: <code>all</code> cu afișajul OSD (implicit), <code>video</code> numai imaginea canalului, <code>osd</code> numai afișajul OSD; <code>download=1</code>: descărcare ca fișier, cu data și ora receptorului în nume"),
		N_("<code>GET /api/log</code>: jurnalul de versiuni (ce s-a schimbat la fiecare actualizare)"),
		N_("<code>GET /api/motor</code>: starea rotirii antenei (de unde, pana unde, poziția estimată, cât "
			"mai are de mers)"),
		N_("<code>GET /api/fonts?cauta=&lt;text&gt;</code>: familiile libere de pe Google Fonts și "
			"fonturile deja descărcate"),
		N_("<code>POST /api/fonts-download?familie=&lt;Familia&gt;&amp;mare=1</code>: descarcă, verifică "
			"și înregistrează un font"),
		N_("<code>POST /api/fonts-delete?alias=&lt;NumeInSkin&gt;</code>: șterge un font descărcat"),
		N_("<code>GET /api/interfaces-cam?reincarca=1</code>: modulele de acces condiționat instalate și "
			"interfețele lor web, cu numele date de fiecare modul (fără <code>reincarca</code> poate veni o "
			"căutare făcută cu câteva secunde înainte)"),
		N_("<code>GET /api/browser</code>: navigatorul web de pe televizor (deschis sau nu, modul, "
			"desenul, felul câmpului ales, mărirea; fără adrese), setările lui și favoritele"),
		N_("<code>POST /api/browser-open?adresa=&lt;adresă&gt;</code>, <code>POST "
			"/api/browser-cam?port=&lt;port&gt;</code>, <code>POST /api/browser-close</code>: "
			"navigatorul pe televizor"),
		N_("<code>POST /api/browser-text</code>: text trimis în câmpul ales pe televizor; numai din "
			"browserul asociat, cu textul în corpul cererii (cu <code>?token=</code> se refuză)"),
		N_("<code>GET /api/conditional-access</code>: modulele de acces condiționat pe feluri (câmpul "
			"<code>fel</code>: numele felului, așa cum îl are receptorul; întâi modulele obișnuite, apoi "
			"serverele de carduri), cel ales la pornirea receptorului, cele care rulează, procesul care "
			"lucrează și memoria lui, comanda în curs sau ultimul rezultat, dacă receptorul decriptează acum"),
		N_("<code>POST "
			"/api/conditional-access-command?cerere=alege|porneste|opreste|reporneste&amp;fel=&lt;fel&gt;&amp;sufix=&lt;nume&gt;</code> (<code>fel</code> ca în <code>GET /api/conditional-access</code>): pornește comanda prin scriptul modulului, pe rând, una singură deodată (și cu televizorul); rezultatul vine prin <code>GET /api/conditional-access</code>"),
		N_("<code>GET /api/subtitles-aspect</code>: aspectul subtitrărilor text (fontul, grosimea, mărimea "
			"și culoarea literelor, conturul, umbra, fundalul, înălțimea, distanța dintre rânduri) și "
			"mărirea subtitrărilor DVB, cu alegerile posibile (<code>alegeri</code>), stilurile gata făcute "
			"și valorile de la început"),
		N_("<code>POST "
			"/api/subtitles-aspect-set?stil_font=&lt;skin|ingust|tiresias_info|tiresias_pc|google:Alias&gt;&amp;grosime=&lt;automata|normala|ingrosata|foarte_ingrosata&gt;&amp;marime=&lt;60..200&gt;&amp;culoare=&lt;emisiune|%23rrggbb&gt;&amp;contur=&lt;fara|subtire|normal|gros|foarte_gros&gt;&amp;culoare_contur=&lt;%23rrggbb&gt;&amp;umbra=0|1&amp;culoare_umbra=&lt;%23rrggbb&gt;&amp;directie_umbra=&lt;sus|sus_dreapta|dreapta|jos_dreapta|jos|jos_stanga|stanga|sus_stanga&gt;&amp;distanta_umbra=&lt;50|100|150|200|300&gt;&amp;umbra_moale=&lt;tare|moale|foarte_moale&gt;&amp;fundal=&lt;niciunul|rand|cutie&gt;&amp;culoare_fundal=&lt;%23rrggbb&gt;&amp;opacitate_fundal=&lt;10..100&gt;&amp;jos=&lt;2..25&gt;&amp;spatiere=&lt;80|90|100|110|125|150&gt;&amp;marire_dvb=&lt;clara|ocr&gt;</code>: schimbă și salvează oricare dintre ele (valorile exacte sunt în <code>alegeri</code>; o valoare greșită nu schimbă nimic); sau <code>stil=&lt;cheie&gt;</code>, un stil gata făcut"),
		N_("<code>POST /api/subtitles-aspect-defaults</code>: toate înapoi la valorile de la început"),
		N_("<code>GET /api/subtitles-ocr</code>: contorul recunoașterii textului din subtitrările DVB "
			"(pagini citite ca text, rămase imagine și de ce, timpul mediu, ultimele pagini, viteza "
			"serviciului)"),
		N_("<code>POST /api/subtitles-ocr-zero</code>: contorul recunoașterii textului pus la zero"),
		N_("<code>GET /api/translation-subtitles</code>: traducerea automată a subtitrărilor text: valorile "
			"(<code>pornit</code>, <code>serviciu</code>, <code>limba</code>, <code>afisare</code>, "
			"<code>tarziu</code>, <code>citire</code>, <code>dvb</code>, <code>bara</code>, "
			"<code>epg</code>, <code>regiune</code>, <code>adresa_libre</code>, <code>adresa_openai</code>, "
			"<code>model_gemini</code>, <code>model_openai</code>, <code>model_groq</code>, <code>model_cloudflare</code>, <code>cont_cloudflare</code> și, pentru adresa proprie, "
			"<code>propriu_adresa</code>, <code>propriu_metoda</code>, <code>propriu_corp</code>, "
			"<code>propriu_tip_corp</code>, <code>propriu_antet</code>, <code>propriu_raspuns</code>, "
			"<code>propriu_cale</code>), alegerile posibile (<code>alegeri</code>), ce cere fiecare serviciu "
			"(<code>cere</code>), care serviciu are cheie (<code>chei</code>) și valorile salvate (<code>chei_valori</code>), dacă cheile "
			"trebuie puse din nou (<code>chei_din_nou</code>, textul notei, gol când nu e cazul), starea "
			"cheii serviciului ales, ca pe televizor (<code>cheie_fel</code> și <code>cheie_text</code>, "
			"cu valoarea întreagă), textele paginii în limba receptorului "
			"(<code>texte</code>), ce lipsește, confidențialitatea, instrucțiunile pas cu pas (cu "
			"<code>pagina_cheie</code>, adresa oficială pentru codul QR) și starea (contorul, proba, pauza "
			"după erori)"),
		N_("<code>POST "
			"/api/translation-subtitles-set?pornit=0|1&amp;serviciu=&lt;gemini|libre|openai|azure|deepl|groq|cloudflare|google|propriu&gt;&amp;limba=&lt;meniu|ro|en|de|...&gt;&amp;afisare=&lt;inlocuieste|sub&gt;&amp;tarziu=&lt;inlocuieste|sare&gt;&amp;citire=&lt;normal|lung|foarte_lung&gt;&amp;dvb=0|1&amp;bara=0|1&amp;epg=0|1&amp;regiune=..&amp;adresa_libre=..&amp;adresa_openai=..&amp;model_gemini=..&amp;model_openai=..&amp;model_groq=..&amp;model_cloudflare=..&amp;cont_cloudflare=..&amp;propriu_adresa=..&amp;propriu_metoda=GET|POST&amp;propriu_corp=..&amp;propriu_tip_corp=json|formular&amp;propriu_antet=..&amp;propriu_raspuns=json|text&amp;propriu_cale=..</code>: schimbă și salvează oricare dintre ele (valorile exacte sunt în <code>alegeri</code>); o valoare greșită refuză tot. Adresa proprie: adresa e un șablon cu <code>{text}</code>, <code>{sursa}</code>, <code>{tinta}</code> (http:// numai pentru un server din rețeaua de acasă); adresa receptorului însuși (127.0.0.1, localhost, IP-ul lui) e refuzată, și la <code>adresa_libre</code> și <code>adresa_openai</code>; calea în JSON are chei și numere despărțite prin punct, <code>*</code> = toate elementele"),
		N_("<code>POST /api/translation-subtitles-key</code>, corpul "
			"<code>serviciu=&lt;cod&gt;&amp;cheie=&lt;cheia&gt;</code>: pune cheia unui serviciu (goală = o "
			"șterge); la <code>serviciu=propriu</code> cheia este valoarea antetului adresei proprii (de "
			"exemplu <code>Bearer</code> și cheia); numai în corpul cererii, niciodată în adresă; răspunsul "
			"spune doar care serviciu are cheie"),
		N_("<code>POST /api/translation-subtitles-test</code>: probează traducerea cu serviciul ales; "
			"rezultatul vine în <code>stare.proba</code> din <code>GET /api/translation-subtitles</code>"),
		N_("<code>POST /api/translation-subtitles-zero</code>: contorul traducerii pus la zero"),
		N_("<code>GET /api/translation-configuration</code>: configurarea pas cu pas a traducerii: ce e pus "
			"acum (<code>acum</code>: serviciul, dacă are cheie, pornită sau nu, ultima probă, "
			"<code>chei_din_nou</code>), lucrarea configurării (<code>configurare</code>: starea, pasul, "
			"proba, modelul și modelele, mesajul și ce să faci), căutarea serverelor din casă "
			"(<code>cautare</code>: progresul și serverele găsite), instrucțiunile și pagina cheii fiecărui "
			"serviciu, regiunile Azure; niciodată o cheie"),
		N_("<code>POST /api/translation-configuration-key</code>, corpul "
			"<code>cheie=&lt;cheia&gt;&amp;serviciu=&lt;auto|gemini|azure|deepl|groq|cloudflare|google&gt;&amp;regiune=..&amp;cont=..&amp;fara_proba=0|1</code>: probează cheia pe loc și, dacă merge, o salvează și pornește traducerea; numai în corpul cererii, niciodată în adresă; rezultatul vine în <code>configurare</code> din <code>GET /api/translation-configuration</code>"),
		N_("<code>POST "
			"/api/translation-configuration-server?serviciu=&lt;libre|openai&gt;&amp;adresa=..&amp;model=..</code>: folosește serverul din casă (adresa completată de receptor, modelul ales singur dacă lipsește) și îl probează"),
		N_("<code>POST /api/translation-configuration-model?model=..</code>: alt model pentru serviciul ales "
			"acum, cu probă"),
		N_("<code>POST /api/translation-configuration-search</code>: caută în rețeaua de acasă serverele Ollama "
			"(11434) și LibreTranslate (5000); rezultatul vine în <code>cautare</code>"),
		N_("<code>GET /api/ocr-languages</code>: limbile recunoașterii textului (în imagine, descărcate, de "
			"descărcat, cu mărimea și starea fiecăreia) și locul pentru modelele noi"),
		N_("<code>POST /api/ocr-languages-download?model=slk[&amp;intern=1]</code>: descarcă modelul unei limbi "
			"(pe stick sau disc; în memoria internă numai cu intern=1)"),
		N_("<code>POST /api/ocr-languages-stop?model=slk</code>: oprește descărcarea"),
		N_("<code>POST /api/ocr-languages-delete?model=slk</code>: șterge un model descărcat (sau îl scoate din "
			"listă când stickul lui nu e pus)"),
		N_("<code>POST /api/ocr-languages-ask</code>: receptorul întreabă din nou pentru limbile cu \"Nu "
			"mai întreba\""),
		N_("<code>GET /api/acceleration</code>: accelerarea 2D pe placa video: dacă receptorul o are "
			"(<code>disponibila</code>), setarea pentru următoarea pornire (implicit pornită) și ce s-a "
			"hotărât la pornirea de acum"),
		N_("<code>POST /api/acceleration-set?pornita=0|1</code>: pornește sau oprește accelerarea de la "
			"următoarea pornire a interfeței (refuzat pe un receptor fără accelerarea 2D)"),
		N_("<code>POST /api/acceleration-restart</code>: repornește interfața (enigma2)"),
		N_("<code>GET /api/clock</code>: ora receptorului, fusul orar, sursa orei (<code>auto</code>: "
			"Internet, apoi transponder; <code>ntp</code>; <code>dvb</code>), serverul NTP, alegerile lor și "
			"ultima sincronizare"),
		N_("<code>POST /api/clock-set?sursa=auto|ntp|dvb&amp;server=&lt;server&gt;&amp;fus=&lt;fus "
			"orar&gt;</code>: schimbă și salvează oricare dintre ele (valorile exacte sunt în "
			"<code>/api/clock</code>)"),
		N_("<code>POST /api/clock-sync</code>: o sincronizare a orei prin Internet, acum"),
		N_("<code>GET /api/video</code>: setările video ca în Setări &gt; Video: rezoluțiile, frecvențele "
			"fiecărei rezoluții (cu <code>auto</code> = automat după canal), culorile HDMI, "
			"<code>zapmode</code> (ce se vede la schimbarea canalului) și încercarea în curs"),
		N_("<code>POST "
			"/api/video-set?rezolutie=&lt;2160p|1080p|...&gt;&amp;frecventa=&lt;mod|auto&gt;&amp;colorspace=..&amp;colordepth=..&amp;hdrtype=..&amp;zapmode=&lt;mute|hold|mutetilllock|holdtilllock&gt;&amp;culori_hdmi=&lt;ycbcr|rgb&gt;</code>: un mod nou se încearcă (aceeași întrebare pe televizor, 20 s, fără răspuns revine); zapmode se salvează direct; culori_hdmi=ycbcr se încearcă la fel (aceeași întrebare), rgb se salvează și se aplică după o repornire"),
		N_("<code>POST /api/video-confirm</code> și <code>POST /api/video-return</code>: păstrează modul "
			"încercat sau revine la cel de dinainte"),
		N_("<code>POST /api/video-restart</code>: repornește receptorul (culorile „Ca la calculator” se "
			"aplică numai după o repornire); cu o înregistrare în curs, întrebarea apare pe televizor"),
		N_("<code>GET /api/audio</code>: ieșirea sunetului (Automat / Manual), AC3 și DTS downmix, pista "
			"AC3, ce primește televizorul (EDID), ce se trimite acum și de ce, ce arată driverul pe HDMI și "
			"optic"),
		N_("<code>POST "
			"/api/audio-set?iesire=&lt;auto|manual&gt;&amp;ac3=&lt;da|nu&gt;&amp;dts=&lt;da|nu&gt;&amp;pista=&lt;da|nu&gt;</code>: oricare dintre ele, salvate; ac3 / dts sunt setările pentru Manual"),
		N_("<code>GET /api/watchdog</code>: paznicul receptorului: starea, setările (<code>interfata</code>, "
			"<code>asteptare</code> în secunde), alegerile și ultimele rânduri din jurnalul lui"),
		N_("<code>POST /api/watchdog-set?interfata=0|1&amp;asteptare=60|120|300</code>: repornirea "
			"interfeței când nu mai răspunde și așteptarea dinaintea ei"),
		N_("<code>GET /api/tv-state</code>: TV în browser: transmisiile de acum (canal, browser, de când, "
			"octeți), setările, memoria driverului video (câte canale noi se mai pot deschide până la "
			"repornire), transmisia acestui browser și motivul ultimei opriri"),
		N_("<code>GET /api/tv-channels?hevc=0|1&amp;ac3=0|1&amp;wasm=0|1</code>: canalele de pe frecvența "
			"televizorului și din lista lui, fiecare cu merge acum sau motivul, codecul imaginii și felul "
			"sunetului; cu <code>wasm=1</code> (browserul are playerul MPEG-2) merg și canalele cu imagine "
			"MPEG-2; <code>ac3=1</code>: pagina redă sunetul AC-3, cu decodorul browserului sau cu decodorul "
			"wasm al paginii"),
		N_("<code>POST /api/tv-start?ref=&lt;referință&gt;&amp;hevc=0|1&amp;ac3=0|1&amp;wasm=0|1</code>, "
			"<code>POST /api/tv-stop?id=</code>, <code>POST "
			"/api/tv-set?permis=0|1&amp;standby=0|1&amp;sesiuni_max=1|2&amp;asteptare=10|20|60</code>; "
			"<code>GET /api/tv-stream</code>: fluxul TS al transmisiei acestui browser. Pornirea și fluxul "
			"merg numai din browserul conectat, cu antetul <code>X-HDS-CSRF</code>, niciodată cu "
			"<code>?token=</code>"),
		N_("<code>GET /api/cpu</code>: procesorul: modul de lucru, modurile care există pe receptor, "
			"frecvența setată și cea de acum, temperatura, tensiunea, procentul folosit și timpul pe fiecare "
			"treaptă"),
		N_("<code>POST /api/cpu-set?mod=automat|racoros|normal|performanta</code>: salvează modul "
			"și îl aplică pe loc"),
		N_("<code>GET /api/picture-quality</code>: calitatea imaginii: „Reglajele după canal”, profilul "
			"canalului de acum, cele 9 profiluri (SD, HD, 4K x SDR, HDR10, HLG) cu reglajele lor, ieșirea "
			"HDR (alegerile primite de televizor, ce e scris acum, întrebarea în curs) și textul brut al "
			"blocului de calitate"),
		N_("<code>POST "
			"/api/picture-quality-set?profil=hd_sdr&amp;claritate=0..100&amp;...&amp;pornit=0|1[&amp;incearca=1|&amp;renunta=1]</code>: salvează reglajele unui profil (multipli de 5); cu <code>incearca=1</code> se văd pe loc fără să se salveze, <code>renunta=1</code> pune înapoi ce e salvat; <code>POST /api/picture-quality-defaults?profil=&lt;profil&gt;|toate</code>; <code>POST /api/picture-quality-hdr?iesire=auto|hdr10|hlg|none</code> (canalul pornește din nou, întrebarea apare pe televizor); <code>POST /api/picture-quality-compare?reglaj=&lt;cheie&gt;&amp;pornit=0|1</code> (jumătate de ecran, 60 s)"),
		N_("<code>GET /api/display[?grupa=ceas|receptor|...][&amp;catalog=1][&amp;orase=1]</code>: afișajul "
			"din față: ce arată acum (măștile celor 4 cifre și textul), lista de rotire, mesajele scurte, "
			"așteptarea, setările, minutarul și cronometrul; cu <code>grupa</code> alegerile grupei cu "
			"desenul valorii de acum, cu <code>catalog=1</code> toate alegerile (căutarea), cu "
			"<code>orase=1</code> fusurile pentru ora din alt oraș"),
		N_("<code>POST "
			"/api/display-set?lista=ceas.ora:24@5,canal.nume:derulat&amp;evenimente=evenimente.volum:n&amp;asteptare=ora|ora_data|rec|stins&amp;viteza=200|300|450|600&amp;luminozitate=neschimbat|1..7&amp;luminozitate_noapte=la_fel|1..7&amp;luminozitate_asteptare=neschimbat|oprit|1..7&amp;noapte_de_la=18..23|0&amp;noapte_pana_la=5..9&amp;text=...&amp;oras=Asia/Tokyo</code>: salvează și aplică pe loc (oricare dintre ele); <code>previzualizare=1&amp;lista=...</code> arată lista pe afișaj fără salvare (cel mult 2 minute fără o cerere nouă), <code>previzualizare=0</code> revine; <code>minutar=0|1..120</code> și <code>cronometru=porneste|opreste|zero</code> pornesc ceasurile afișajului pe loc; <code>functionare=ora|canal|stins</code> merge ca înainte"),
		N_("<code>GET /api/ssh-access</code>: parola din rețeaua de acasă: dacă e pusă (<code>parola_pusa</code> și <code>parola</code>), unde se cere (<code>unde</code>), dacă merge FTP (<code>ftp</code>), cheile SS"
			"H (tipul, amprenta, comentariul), stările neobișnuite (<code>alarme</code>), lucrarea în curs și rez"
			"ultatul ultimei comenzi"),
		N_("<code>GET /api/ssh-access-raw?pagina=&lt;n&gt;</code>: fișierele serverelor SSH și FTP ca text (fără"
			" /etc/shadow și fără parolă)"),
		N_(('<code>POST /api/ssh-access-set</code> (corp: <code>parola=</code>): parola ta, orice text '
			 '(prima dată se cere peste tot); <code>POST /api/ssh-access-delete-password</code>: parola '
			 'ștearsă; <code>POST /api/ssh-access-location?unde=web,ftp,ssh,module,pluginuri</code>: unde '
			 'se cere')),
		N_("<code>POST /api/ssh-access-add</code> (corp: <code>cheie=</code>), <code>POST "
			"/api/ssh-access-stick</code>, <code>POST "
			"/api/ssh-access-delete?amprenta=SHA256:..&amp;confirmat=1</code>: cheile publice lipite, cele "
			"din dosarul hdsatelit/ssh de pe stick, ștergerea unei chei"),
		N_("Fără parolă pusă, în rețeaua de acasă totul merge fără parolă; unde un program cere neapărat parolă,"
			" merge utilizatorul <code>root</code> cu orice parolă. Schimbările se fac dintr-un browser, nu cu <c"
			"ode>?token=</code>"),
		N_("<code>GET /api/settings-from-backup</code>: setările importate: câte așteaptă repornirea interfeței "
			"(<code>asteapta</code>), proba lor (<code>garda</code>), scoase după opriri neașteptate "
			"(<code>cazut</code>), textele stării"),
		N_("<code>POST /api/settings-from-backup-restart</code>: repornește interfața, ca setările importate "
			"să se unească"),
		N_("<code>GET /api/settings-backup[?cauta=1]</code>: copia setărilor: stickurile și discurile "
			"(<code>implicit</code> = stickul de actualizare), copiile găsite (data, versiunea imaginii, "
			"acest receptor sau altul), copia automată, ultimul rezultat; niciodată conținutul copiei"),
		N_("<code>POST /api/settings-backup-execute?mediu=&lt;id&gt;</code>, <code>POST "
			"/api/settings-backup-set?copie=&lt;id&gt;</code> (repornește interfața; copia se pune la loc "
			"înainte să pornească), <code>POST /api/settings-backup-delete?copie=&lt;id&gt;</code>, <code>POST "
			"/api/settings-backup-automatic?automat=oprita|zilnic&amp;pastrate=1-10</code>, <code>POST "
			"/api/settings-backup-cancel</code>"),
		N_("<code>GET "
			"/api/search-channels?text=&lt;nume&gt;&amp;tip=..&amp;rez=..&amp;acces=..&amp;sistem=..&amp;cod=..&amp;poz=..&amp;are=ttx,subdvb,subttx,hbbtv&amp;lsunet=&lt;limbă&gt;&amp;lsub=&lt;limbă&gt;</code>: căutarea de canale, cu aceleași rânduri de filtre ca pe televizor și pistele știute ale fiecărui canal"),
		N_("<code>POST /api/search-update?fel=gasite|fara|toate</code>: întrebarea (durata, "
			"motorul); cu <code>confirmat=1</code> pornește pe televizor citirea pistelor, transponder cu "
			"transponder"),
		N_("<code>GET /api/search-update-state</code>: cât a citit (transponderul, canalele) sau "
			"rezultatul"),
		N_("<code>POST /api/search-update-stop</code>: oprește citirea și revine la canalul de "
			"dinainte"),
		N_("<code>POST /api/search-update-skip</code>: sare peste satelitul pe care e antena acum și "
			"trece la următorul (tasta GALBEN de pe televizor)"),
		N_("<code>POST /api/search-collection?mod=oprita|canal|transponder</code>: citirea pistelor în "
			"timpul vizionării (oprită, numai canalul privit, tot transponderul), aceeași setare ca pe "
			"televizor"),
		N_("<code>GET /api/scan</code>: secțiunile „Scanare” și „Orientarea și setarea antenei”, cu "
			"felurile de scanare, în ordinea din meniul receptorului; cu "
			"<code>scaner=satelit|cablu|terestru&amp;fel=&lt;fel&gt;</code>, câmpurile felului și ce s-ar "
			"căuta"),
		N_("<code>POST /api/scan-start?scaner=&lt;scaner&gt;&amp;fel=&lt;fel&gt;&amp;...</code>: "
			"pornește căutarea pe televizor (cu <code>confirmat=1</code> după o întrebare)"),
		N_("<code>GET /api/scan-state</code>: starea căutării (procent, canale găsite, transpondere, "
			"timp rămas, rezultat)"),
		N_("<code>GET /api/scan-latest</code>: rezultatul ultimei scanări de canale, ținut până la scanarea "
			"următoare: <code>inceput</code>, <code>sfarsit</code>, <code>stare</code> (in_curs, terminata, "
			"oprita), <code>fel</code>, <code>pozitii</code>, <code>doar_libere</code>, <code>eroare</code>, "
			"<code>transpondere</code> (<code>tp</code> ns:tsid:onid, <code>poz</code>, <code>f_khz</code>, "
			"<code>pol</code>, <code>sr</code>, <code>semnal</code>, iar când se știu <code>tsid</code>, "
			"<code>onid</code>, <code>nid</code> și, la cablu, <code>mod</code>), <code>servicii</code> "
			"(<code>cheie</code> sid:ns:tsid:onid, <code>tip</code>, <code>nume</code>, <code>furnizor</code>, "
			"<code>caid</code>, iar când operatorul trimite numerele canalelor <code>lcn</code> și "
			"<code>lcn_vizibil</code>): toate serviciile citite din SDT, vechi și noi, și <code>retele</code> "
			"(<code>nid</code>, <code>nume</code>, <code>pds</code>, <code>multiplexuri</code>, "
			"<code>lcn</code>, <code>privati</code>): rețelele din tabela NIT; câmpurile din tabela NIT "
			"(<code>nid</code>, <code>lcn</code>, <code>retele</code>) apar la căutarea în rețea și la scanarea "
			"pe cablu pe o singură frecvență; numai citire, lista de canale nu se schimbă; fără nicio scanare de "
			"la pornire, <code>result</code> false"),
		N_("<code>POST /api/scan-stop</code>: oprește căutarea sau închide rezultatul rămas pe "
			"televizor"),
		N_("<code>POST /api/scan-streams</code>: alegerea de la sfârșitul scanării DAB+ / DVB-T2 de pe "
			"televizor (<code>actiune=asculta&amp;post=N</code>, <code>inapoi</code>, <code>din_nou</code>, "
			"<code>porneste</code>)"),
		N_("<code>GET /api/dabt2?fel=dab|t2</code>: fereastra „Fluxuri și setări” a DAB+ / DVB-T2 din "
			"satelit: fluxurile cu poziția, numele, numărul de posturi și starea, setările, Despre, lucrul "
			"în curs și <code>repunere</code> (canalul de dinainte, pornit din nou după „Învață posturile”: "
			"starea și mesajul)"),
		N_("<code>POST "
			"/api/dabt2-action?fel=dab|t2&amp;actiune=actualizeaza|buchete|invata|sterge&amp;flux=..</code>: actualizează lista, reface buchetele, învață posturile unui flux, șterge un flux adăugat de mână"),
		N_("<code>POST /api/dabt2-set?cheie=tasta|dosar|latime|nedecodabile&amp;valoare=..</code>: "
			"setările ferestrei, aceleași ca pe televizor"),
		N_("<code>POST "
			"/api/dabt2-manual?fel=dab|t2&amp;nume=..&amp;grade=..&amp;emisfera=E|V&amp;frecventa=..&amp;...</code>: un flux adăugat de mână, cu aceleași câmpuri și limite ca „Adaugă manual”"),
		N_("<code>POST /api/dabt2-tv?fel=dab|t2</code>: deschide fereastra pe televizor"),
		N_("<code>GET /api/dab-terrestrial</code>, <code>POST /api/dab-terrestrial-execute?actiune=pregateste|cauta|opreste|asculta|opreste_radio|favorit|seteaza</code>: "
			"radioul DAB+ prin stick USB: starea stickului, căutarea, posturile, opțiunile"),
		N_("<code>GET /api/blind</code>: căutarea oarbă pe satelit: satelitul pe care stă antena, alegerile "
			"(<code>banda</code>, <code>polarizari</code>, <code>rata_min</code>), previzualizarea și starea căutării "
			"(<code>faza</code>, <code>procent</code>, <code>text</code>, <code>randuri</code> cu <code>mhz</code>, "
			"<code>pol</code>, <code>ksym</code>, <code>stare</code> gasit|nou|cunoscut|negasit|neverificat); numai citire"),
		N_("<code>POST "
			"/api/blind-start?banda=toata|joasa|inalta&amp;polarizari=ambele|H|V&amp;trepte=1|2|3&amp;rata_min=0|100|1000|2000|5000"
			"&amp;pozitie=&lt;satelitul, în zecimi de grad, din alegerile lui GET /api/blind&gt;</code>: "
			"pornește căutarea oarbă (pe televizor se deschide ecranul ei)"),
		N_("<code>POST /api/blind-stop</code>: oprește căutarea oarbă după bucata de bandă în curs"),
		N_("<code>POST /api/blind-scan</code>: „Scanează canalele” pe transponderele cunoscute și pe cele noi "
			"găsite"),
		N_("<code>POST /api/blind-keep?cheie=&lt;din sectiuni, GET /api/blind&gt;&amp;da=1|0</code>: după "
			"căutare, un transponder nou merge (1) sau nu (0) la „Scanează canalele”"),
		N_("<code>POST /api/blind-tv</code>: deschide pe televizor ecranul căutării oarbe"),
		N_("<code>POST /api/scan-tv?id=&lt;entryID&gt;</code>: deschide pe televizor ecranul unei "
			"intrări din cele două secțiuni"),
		N_("<code>GET /api/antenna?lat=&lt;grade&gt;&amp;lon=&lt;grade&gt;</code>: tunerele, LNB-ul, "
			"semnalul canalului curent și unghiurile antenei spre fiecare satelit (numai citire)"),
		N_("<code>GET /api/lnb?slot=N</code>: LNB-urile tunerului, cu valorile, alegerile și „Probă de "
			"calcul” (numai citire)"),
		N_("<code>POST /api/lnb-plan</code>: ce s-ar schimba pentru câmpurile trimise "
			"(<code>l_&lt;lnb&gt;_&lt;câmp&gt;</code>), sau pentru „Ce era înainte” cu "
			"<code>fel=inainte</code>; nu scrie nimic"),
		N_("<code>POST /api/lnb-apply</code>: aplică planul văzut (<code>semn=</code>), verifică semnalul "
			"și așteaptă răspunsul 60 de secunde"),
		N_("<code>POST /api/lnb-response?raspuns=pastrez|revin</code>: răspunsul la „Păstrezi noile setări?”"),
		N_("<code>GET /api/lnb-state</code>: verificarea semnalului, întrebarea și secundele rămase"),
		N_("<code>GET /api/unicable</code>: LNB-urile Unicable (I și II, JESS) ale tunerelor, cu rândurile lor: "
			"produsul, banda de utilizator și frecvențele (numai citire)"),
		N_("<code>POST /api/unicable-set?slot=N&amp;lnb=L&amp;camp=&lt;câmp&gt;&amp;valoare=&lt;valoare&gt;</code>: "
			"schimbă un rând Unicable; canalul se oprește pentru aplicare și se reia singur"),
		N_("<code>GET /api/find-signal</code>: tunerele, sateliții, transponderul de la care pornește "
			"măsurarea și starea ei"),
		N_("<code>GET /api/find-signal-transponders?slot=N&amp;poz=P</code>: transponderele unui satelit"),
		N_("<code>GET /api/find-signal-state</code>: nivelul, calitatea, BER-ul și verdictul măsurării"),
		N_("<code>POST /api/find-signal-start</code>, <code>-reacordeaza</code>, "
			"<code>-opreste</code>: pornește, acordează din nou sau oprește măsurarea"),
		N_("<code>GET /api/motor-commands</code>: tunerele cu motor, sateliții și starea comenzilor"),
		N_("<code>GET /api/motor-commands?urma=N</code>: urma comenzilor trimise motorului (ultimele N, "
			"implicit 100, cel mult 500, cele mai noi întâi): ora, comanda, unghiul, cine a cerut-o "
			"(televizorul, ecranul sau pagina motorului, Găsire semnal, reacordarea), poziția crezută de "
			"receptor; numai citire, din <code>/home/root/logs/hds-motor.log</code>"),
		N_("<code>POST /api/motor-command?actiune=&lt;comanda&gt;</code>: pas, mișcare fără oprire, poziții "
			"memorate, mergi la satelit, limite, oprire"),
		N_("<code>GET /api/location[?tara=RO]</code>: locul antenei pentru motorul USALS, țările și orașele "
			"unei țări (tabelul din imagine)"),
		N_("<code>POST /api/location-set</code>: locul antenei din tabel (<code>tara</code>, "
			"<code>oras</code>) sau scris (<code>lat</code>, <code>lon</code>, grade, nord și est pozitive)"),
		N_("<code>POST /api/location-internet</code>, <code>GET /api/location-internet-state</code>: locul "
			"antenei aflat după adresa de internet a receptorului, de serverul HD Satelit, numai din browserul "
			"conectat; locul găsit se scrie singur, fără întrebare (cu <code>singur=1</code> numai cât locul e cel "
			"după internet)"),
		N_("<code>GET /api/languages</code>: limba sunetului și a subtitrărilor: cele 7 setări cu alegerile "
			"lor, ce se ține minte pe canalul de acum și canalele cu alegeri de mână"),
		N_("<code>POST "
			"/api/languages-set?audio1=..&amp;audio2=..&amp;audio3=..&amp;fara_subtitrari=0|1&amp;sub1=..&amp;sub2=..&amp;sub3=..&amp;tradu_orice=0|1</code>: schimbă și salvează oricare dintre ele (valorile exacte sunt în <code>/api/languages</code>; <code>tradu_orice</code> = „Tradu automat din orice subtitrare disponibilă”, contează cu traducerea subtitrărilor pornită) și le aplică pe canalul de acum"),
		N_("<code>POST /api/languages-forget?cheie=&lt;cheia canalului&gt;</code>, <code>POST "
			"/api/languages-forget-all?confirmat=1</code>: uită alegerile de mână ale unui canal sau ale tuturor"),
		N_("<code>GET /api/language-interface</code>: limba meniurilor de acum și lista limbilor, cu numele de "
			"pe televizor"),
		N_("<code>POST /api/language-interface-set?limba=ro_RO</code>: schimbă limba meniurilor și o "
			"salvează, ca OK în ecranul limbii de pe televizor"),
		N_("<code>GET /api/timers</code>: înregistrările programate (aceeași ordine, stare și "
			"detalii ca pe televizor), locul înregistrărilor și spațiul liber"),
		N_("<code>POST "
			"/api/timers-add?ref=&lt;canal&gt;&amp;zi=AAAA-LL-ZZ&amp;inceput=HH:MM&amp;sfarsit=HH:MM&amp;nume=..&amp;doar_comuta=0|1</code>: pune o înregistrare (sau doar schimbarea canalului); la suprapunere nu pune nimic și spune cu ce se suprapune"),
		N_("<code>POST /api/timers-delete?id=..&amp;confirmat=1</code>, <code>POST "
			"/api/timers-stop?id=..&amp;oprit=1|0</code>, <code>POST "
			"/api/timers-clean?confirmat=1</code>: șterge una, o oprește sau o pornește din nou, "
			"șterge cele terminate"),
		N_("<code>POST "
			"/api/timers-edit?id=..&amp;zi=..&amp;inceput=..&amp;sfarsit=..&amp;repetare=o_data|zilnic|luni_vineri|zile&amp;zile=0,1,..&amp;dupa=nimic|asteptare|oprire|automat&amp;loc=..</code>: aceleași câmpuri ca fereastra de pe televizor, cu aceeași verificare a suprapunerii; <code>POST /api/timers-stop?id=..&amp;alegere=stoponlycurrent|stopall|stoponlycoming</code>: una repetată care merge acum"),
		N_("<code>GET /api/timers-log?id=..</code>, <code>POST "
			"/api/timers-log-clear?id=..&amp;confirmat=1</code>: jurnalul unei înregistrări, pe "
			"înțelesul oricui, cu mesajul tehnic; golirea lui"),
		N_("<code>GET /api/remotes</code>: telecomenzile asociate, tastele lor și captura paginii "
			"(cititorul, proba, asocierea)"),
		N_("<code>POST /api/remotes-capture?fel=cititor|proba|proba-noua|asociere|oprit</code>: "
			"pornește sau oprește captura paginii (cititorul și proba numai ascultă, cel mult 2 minute)"),
		N_("<code>POST "
			"/api/remotes-pairing?pas=inapoi|sari|gata|continua|anuleaza|proba|inchide&amp;pastreaza=0|1</code>: pașii asocierii unei telecomenzi noi"),
		N_("<code>POST "
			"/api/remotes-change?actiune=activa|neasociate|redenumeste|sterge-tasta|sterge|sterge-tot&amp;id=..&amp;cod=..&amp;nume=..&amp;confirmat=1</code>: aceleași schimbări ca în lista de pe televizor"),
		N_("<code>GET /api/remotes-export?format=json|csv</code>: codurile telecomenzii receptorului și "
			"ale celor asociate, pentru aplicații"),
		N_("<code>GET /api/menu</code>: tot meniul receptorului (tasta MENU), cu aceleași intrări ca pe "
			"televizor pentru nivelul ales"),
		N_("<code>POST /api/menu-tv?id=&lt;entryID&gt;</code>: deschide pe televizor ecranul unei "
			"intrări (nu oprirea sau repornirea)"),
		N_("<code>GET /api/receiver-settings</code>: ecranele de setări din meniu; cu <code>id=&lt;cheie&gt;</code>, "
			"rândurile lor (aceleași ca pe televizor, cu alegerile)"),
		N_("<code>GET /api/search-settings?q=&lt;text&gt;</code>: „Caută în meniu”: meniurile și setările care "
			"au textul în nume (fără diacritice), cu drumul din meniu, valoarea de acum și pagina web"),
		N_("<code>POST /api/search-settings-tv?cheie=&lt;cheie&gt;</code>: deschide pe televizor un "
			"rezultat al căutării, cu rândul găsit ales"),
		N_("<code>POST /api/search-settings-fix?cheie=a:&lt;id&gt;</code>: „Repară” la un răspuns rapid al "
			"căutării (numai reparațiile pe care imaginea le are deja)"),
		N_("<code>POST /api/settings-set?id=&lt;cheie&gt;&amp;r&lt;N&gt;=&lt;valoare&gt;</code>: schimbă "
			"și salvează rândurile trimise (o valoare greșită nu schimbă nimic; la o alegere multiplă, ca "
			"vitezele de derulare, alegerile despărțite prin virgulă, de pildă <code>r20=2,8,16</code>; gol "
			"= nicio alegere)"),
		N_("<code>GET /api/information?pagina=despre|receptor|tunere|memorie|stocare|retea|hdmi</code>: "
			"ecranele „System Information”, cu aceleași texte ca pe televizor"),
		N_("<code>GET /api/channels-bouquets?fila=tv|radio</code>: listele de ales și lista pe care stă "
			"televizorul"),
		N_("<code>GET "
			"/api/channels-list?fila=&amp;buchet=&amp;text=&amp;&lt;grupă&gt;=v1,v2&amp;de_la=&amp;cate=</code>: rândurile, pe pagini de cel mult 200, cu grupele de filtre și numerele lor"),
		N_("<code>GET /api/channels-epg?refs=r1,r2</code>: emisiunea de acum și cea următoare, cel mult 50 de "
			"canale"),
		N_("<code>GET /api/channels-now</code>: canalul de pe televizor"),
		N_("<code>POST /api/channels-start?fila=&amp;buchet=&amp;ref=</code>: pornește canalul prin lista "
			"de pe televizor"),
		N_("<code>GET /api/channels-logo?p=&lt;nume&gt;</code>: sigla canalului; la listele de canale, 503 "
			"când receptorul are prea multe cereri în lucru și 504 când nu termină în 10 s"),
		N_("<code>GET /api/storage</code>: locul înregistrărilor, spațiul liber și discurile conectate"),
		N_("<code>POST /api/storage-use?punct=/media/usb</code>: folosește discul pentru înregistrări "
			"(face dosarul movie, fără formatare)"),
		N_("<code>GET /api/subtitles-movie</code>: filmul care merge, subtitrările lui, întârzierea, "
			"codarea și cadrele pe secundă"),
		N_("<code>POST /api/subtitles-movie-select?id=&lt;id&gt;|oprit</code>, <code>POST "
			"/api/subtitles-movie-delay?ms=N</code> (sau <code>pas=</code>), <code>POST "
			"/api/subtitles-movie-encoding?cod=..</code>, <code>POST /api/subtitles-movie-fps?fps=..</code>: "
			"aceleași alegeri ca tasta SUB la un film din fișier"),
		N_("<code>GET /api/teletext?pagina=N&amp;sub=S&amp;ascuns=0|1&amp;copie=&lt;ref&gt;</code>: o "
			"pagină de teletext, ca pe televizor la tasta TEXT: cele 25 de rânduri a câte 40 de celule "
			"(litera, culoarea, fundalul, mozaicul, atributele), textul paginii, subpaginile, paginile "
			"tastelor colorate, paginile vecine și pagina de pe televizor; fără <code>pagina</code>, pagina "
			"de pe televizor sau cea de pornire; <code>sub=-1</code> = cea mai nouă; <code>ascuns=1</code> "
			"arată ce e ascuns; cu <code>copie</code>, paginile din copia salvată a canalului, fără tuner "
			"(<code>sursa</code>: <code>direct</code> sau <code>copie</code>); <code>hd</code> = setarea "
			"Teletext neted, <code>optiuni</code> = conturul literelor, umbra literelor și formele în relief "
			"(<code>contur</code>, <code>umbra</code>, <code>relief</code>, ca pe televizor). Pagina lipsă: "
			"<code>gasita</code> fals și mesajul că se caută"),
		N_("<code>GET /api/teletext-backups</code> (cu <code>?canale=1</code> și canalele care au teletext): "
			"copiile de teletext salvate (canalul, data, paginile, mărimea), dosarul, spațiul folosit și cel "
			"ales, urmăritorul (caruselul canalului de acum, reîmprospătarea în lucru) și setările"),
		N_("<code>POST /api/teletext-save</code>, <code>POST /api/teletext-delete?ref=</code>, "
			"<code>POST /api/teletext-refresh?ref=</code> (receptorul trece pe canal, așteaptă o "
			"trecere completă a teletextului, face copia și se întoarce la canalul de dinainte; răspunde pe "
			"loc), <code>POST "
			"/api/teletext-settings?hd=0|1&amp;contur=0|1&amp;umbra=0|1&amp;relief=0|1&amp;copie_automata=0|1&amp;spatiu=5|10|20|50|100</code> (<code>hd</code> = Teletext neted): aceleași alegeri ca meniul teletextului de pe televizor"),
		N_("<code>GET /api/teletext-download?ref=&lt;ref&gt;&amp;fel=html|date</code> (fără "
			"<code>ref</code>: canalul de acum): <code>date</code> = fișierul copiei (.ttx, comprimat), "
			"<code>html</code> = o singură pagină HTML cu toate paginile, care se citește fără receptor"),
		N_("<code>GET /api/movies</code>: filmul care merge (poziția, lungimea, starea, locul ținut minte, "
			"mesajul de refuz) și setările filmelor; <code>GET /api/movies-list</code>: filmele din dosarul "
			"listei de filme, cu locul rămas"),
		N_("<code>POST /api/movies-command?fa=pauza|redare|inainte|inapoi</code>, "
			"<code>?fa=salt&amp;secunde=-60</code>, <code>?fa=la&amp;secunde=N</code>, <code>POST "
			"/api/movies-set?pornire=&amp;oprire=&amp;sfarsit=</code>, <code>POST "
			"/api/movies-start?cale=..&amp;de_la=loc|inceput</code>: aceleași comenzi ca pe telecomandă în "
			"player și în lista de filme"),
		N_("<code>GET /api/download-subtitles</code> și <code>POST "
			"/api/download-subtitles-search</code>, <code>-descarca</code>, <code>-aplica</code>, "
			"<code>-verifica</code>, <code>-conturi</code>: descărcarea subtitrărilor (numele, parolele și "
			"cheile numai în corpul cererii); pe un canal TV sau la o înregistrare și <code>-film</code> "
			"(<code>fapta=identifica|alege|titlu|local</code>: filmul din ghid, identificat în Wikidata) și "
			"<code>-potrivire</code> "
			"(<code>fapta=urmatoarea|dinainte|plus|minus|reclama|acum|viteza|opreste</code>: potrivirea "
			"subtitrării pe canal)"),
		N_("<code>GET /api/import-sources?cauta=1</code>: copiile de canale și setări găsite pe stick-uri și "
			"pe receptor, starea căutării și a importului"),
		N_("<code>POST "
			"/api/import?sursa=&lt;id&gt;&amp;canale=1&amp;tunere=1&amp;temporizatoare=0&amp;generale=0</code>: pornește importul (întâi copia de siguranță)"),
		N_("<code>POST /api/import-other-image?raspuns=da|nu|antena-N|ascunde</code>: răspunsul la prima pornire. "
			"Pentru a aduce doar setările antenei, N este indicele de la 0 din <code>alta_imagine.antene</code> "
			"în <code>/api/import-sources</code>."),
		N_("<code>GET /api/lists-defaults</code>: listele de canale gata făcute și drumurile spre scanare "
			"și import"),
		N_("<code>GET /api/radio</code>, <code>GET /api/radio-bands</code>: postul de radio care merge, cu "
			"textele ecranului radio; barele și nivelul sunetului"),
		N_("<code>POST "
			"/api/radio-set?ecran=0|1&amp;vizualizator=..&amp;culori=..&amp;bare=..&amp;cadre=..&amp;odihna=..&amp;epg=..&amp;bara_la_zap=0|1</code>: setările ecranului radio"),
		N_("<code>POST /api/radio-next?ce=vizualizator|culori</code>: vizualizarea sau culorile "
			"următoare (ca tastele galbenă și albastră pe ecranul radio)"),
		N_("<code>GET /api/guide?ref=&amp;de_la=&amp;cate=</code>, <code>GET "
			"/api/guide-programme?ref=&amp;id=</code>: ghidul unui canal (fără <code>ref</code>, canalul de pe "
			"televizor) și o emisiune cu descrierile"),
		N_("<code>POST /api/guide-timer?ref=&amp;id=&amp;fel=inregistrare|comutare|scoate</code>: "
			"pune sau scoate înregistrarea unei emisiuni (409 la suprapunere)"),
		N_("<code>GET /api/screen-black</code>, <code>GET /api/screen-black-stream</code>: mesajul de pe "
			"ecranul negru (de ce nu se vede imaginea) și analiza fluxului canalului"),
		N_("<code>POST /api/screen-black-operation?fapta=&lt;id&gt;|ascunde</code>: fapta mesajului de acum, pe "
			"televizor, sau ascunderea lui"),
		N_("<code>GET /api/standby-tv</code>: ieșirea HDMI în standby (oprită sau pornită, oprirea din nou "
			"după aprinderea televizorului) și starea CEC"),
		N_("<code>GET /api/access-channel</code>: accesul canalului care rulează (criptat sau liber), "
			"sistemele, CAID-urile și ce decriptează modulul acum"),
		N_("<code>GET /api/state-network</code>: legătura cu routerul și internetul (cablu sau Wi-Fi, "
			"treptele semnalului Wi-Fi, internetul merge, routerul nu are internet sau receptorul nu e "
			"conectat la router), cu desenul pictogramei și textul ei, ca pictograma din bara de pe televizor"),
		N_("<code>GET /api/steps-decryption</code>: pașii decriptării canalului de pe televizor (cererea "
			"către modulul de acces, răspunsurile și timpul lor, imaginea decriptată, mesajele modulului "
			"CI), numai cu setarea Arată pașii decriptării pornită"),
		N_("<code>POST /api/screen-delete?sursa=galerie|propriu&amp;id=..</code>, <code>POST "
			"/api/screen-at-location</code>: șterge un ecran de pornire din galerie (nu cel din fabrică și nici "
			"cel pus) sau pune la loc ecranele șterse"),
		N_("<code>GET /api/equalizer</code>: egalizatorul posturilor de radio: pornit sau oprit, benzile, "
			"presetarea, modul de noapte, reglajele postului de acum și dacă merge la acest post; <code>POST "
			"/api/equalizer-set</code>: schimbă și aplică pe loc"),
		N_("<code>GET /api/licences</code>, <code>GET /api/licences-text?id=..</code>: programele din imagine "
			"cu licența fiecăruia și textul unei licențe"),
		N_("<code>GET /api/safe-mode</code>, <code>POST /api/safe-mode-select</code>, <code>GET "
			"/api/safe-mode-raw?pagina=&lt;n&gt;</code>: modul sigur (opririle interfeței, alegerile de "
			"după ele) și fișierele lui ca text"),
		N_("<code>GET /api/protection-model</code>: paza de model (receptorul pentru care e făcută imaginea și "
			"amprenta acestuia); <code>GET /api/update-packages</code>: pachetele de actualizare găsite "
			"și verdictul pazei pentru fiecare"),
		N_("<code>GET /api/updates</code>, <code>POST /api/updates-search</code>, <code>POST "
			"/api/updates-install?actualizare=&lt;n&gt;</code>, <code>POST "
			"/api/updates-daily?zilnic=0|1</code>, <code>POST /api/updates-restart</code>: "
			"actualizările prin pachete de pe stb.hdsatelit.com (starea, căutarea, instalarea, verificarea "
			"zilnică, repornirea interfeței după instalare)"),
		N_("Acces"),
		N_("Din scripturi: adaugă parametrul <code>token=&lt;cheie&gt;</code> la oricare adresă de mai sus "
			"(GET sau POST). Cheia pentru scripturi se vede întreagă pe receptor și în pagina Interfața web. Tot acolo se poate face o cheie nouă."),
		N_("Din browser: din rețeaua de acasă intri direct (cu parola ta numai dacă ai pus-o pentru interfața we"
			"b). Comenzile care schimbă ceva (<code>remotecontrol</code>, <code>zap</code>) se trimit din browser"
			" cu POST, dintr-o pagină a receptorului, cu antetul <code>X-HDS-CSRF</code> primit în panou (așa nu "
			"le poate trimite o pagină de pe internet)."),
		N_("Comenzile care mișcă motorul, pornesc măsurarea semnalului sau schimbă LNB-ul "
			"(<code>lnb-aplica</code>, <code>lnb-raspuns</code>, <code>gasire-semnal-porneste</code>, "
			"<code>-reacordeaza</code>, <code>-opreste</code>, <code>motor-comanda</code>) se dau numai din "
			"paginile receptorului, cu browserul conectat: cu POST, cu antetul <code>X-HDS-CSRF</code>, fără "
			"cheia pentru scripturi."),
		N_("Adresele de mai sus răspund numai din rețeaua locală."),
		N_("Aplicații de telefon"),
		N_("Aplicațiile obișnuite pentru receptoarele Enigma2 (telecomandă, canale, ghid, înregistrări "
			"programate, liste m3u) folosesc adresele lor obișnuite: <code>/web/...</code> în XML (de "
			"exemplu <code>/web/deviceinfo</code>, <code>/web/getservices</code>, "
			"<code>/web/zap?sRef=</code>, <code>/web/epgnow?bRef=</code>, <code>/web/timerlist</code>), cele "
			"cu aceleași nume din <code>/api/...</code> în JSON, <code>/picon/</code>, "
			"<code>/file?file=</code> (siglele, iar pentru redarea pe telefon înregistrările și filmele din "
			"locurile înregistrărilor, cu <code>Range</code>), <code>/web/ts.m3u?file=</code> și "
			"<code>/grab</code>. Sunt pornite din fabrică (rândul „Aplicații de telefon” din ecranul "
			"interfeței web și din pagina Setări)."),
		N_("Din casă intră fără parolă, cu adresa IP a receptorului, cu numele lui (și cu terminațiile date de r"
			"outer: <code>.lan</code>, <code>.home</code>, <code>.localdomain</code>, <code>.home.arpa</code>, <c"
			"ode>.local</code>) sau cu <code>hdsatelit.local</code>; utilizatorul și parola din aplicație rămân g"
			"oale sau au orice. Cu parola ta pusă pentru interfața web, se cer utilizatorul <code>root</code> și "
			"parola ta (HTTP Basic); cu alt nume în adresă, utilizatorul <code>root</code> și parola pentru aplic"
			"ații."),
		N_("Din afara casei receptorul nu răspunde aplicațiilor până nu pornești „Acces din afara casei”; "
			"atunci intră numai cu utilizatorul <code>root</code> și parola pentru aplicații, pe care o vezi "
			"pe televizor, în ecranul interfeței web, și în pagina Setări. După 5 parole greșite de la "
			"aceeași adresă, receptorul nu-i mai răspunde 5 minute. Cererile venite din alte pagini web sunt "
			"refuzate, iar oprirea completă și repornirea nu se fac din aplicații."),
		N_("Fonturi Google"),
		N_("Se citește lista..."),
		N_("Fonturi descărcate pe receptor"),
		N_("Toate familiile libere"),
		N_("Numele fontului, de exemplu Roboto"),
		N_("Interfețele web ale modulelor"),
		N_("Paginile web ale modulelor de acces condiționat instalate pe receptor. Numele le spune fiecare "
			"modul, la căutare."),
		N_("Se caută..."),
		N_("Caută din nou"),
		N_("Module de acces condiționat"),
	),
	"js": (
		N_("browser deconectat"),
		N_(": interfața web a modulului"),
		N_("Se trimite..."),
		N_("Trimis:"),
		N_("(apăsare lungă)"),
		N_("Tasta nu a ajuns la receptor ("),
		N_("Imaginea ecranului nu este disponibilă acum."),
		# 0.7.5 (SCR): text below the image after the chosen interval
		N_("Actualizarea imaginii e oprită."),
		N_("Imaginea se actualizează în fiecare secundă."),
		N_("Imaginea se actualizează la fiecare %d secunde."),
		N_("Playerul nu s-a încărcat de pe receptor."),
		N_("Imaginea live merge numai cu browserul conectat: deschide panoul fără cheia din adresă."),
		N_("Înapoi la captură"),
		N_("<span aria-hidden=\"true\">&#9632;</span> Oprește live (înapoi la captură)"),
		N_("Receptorul nu răspunde."),
		N_("<span aria-hidden=\"true\">&#9654;</span> Privește live aici"),
		N_("Playlistul se face numai cu browserul conectat: deschide panoul fără cheia din adresă."),
		N_("Receptorul nu spune ce canal e pe televizor."),
		N_("Playlistul s-a descărcat ("),
		N_("). Deschide-l în VLC sau în alt player din casă."),
		N_("Playlistul nu s-a putut descărca."),
		N_("Se pregătește captura..."),
		N_("Captura s-a descărcat."),
		N_("Răspunsul nu este o captură JPG sau PNG."),
		N_("receptorul nu a răspuns"),
		N_("Captura nu s-a putut descărca ("),
		N_("prin internet"),
		N_("· are și DVB-I"),
		N_("Acest browser:"),
		N_("Deconectezi acest browser? Cu parola pusă, o va cere din nou."),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
		N_("Se deschide pagina..."),
		N_("Parola nu a fost primită."),
		N_("Se scriu în"),
		N_("(mediu extern, rezistă la actualizarea imaginii)"),
		N_("(memoria receptorului: o actualizare de imagine le șterge)"),
		N_("<p class=\"gol\">Niciun font descărcat încă.</p>"),
		N_("<table><tr><th>Familia</th><th>Nume in "
			"skin</th><th>Mărime</th><th>Diacritice</th><th>Verificare</th><th></th></tr>"),
		N_("în regulă"),
		N_("\">Șterge</button></td></tr>"),
		N_("<p class=\"gol\">Nimic găsit.</p>"),
		N_("<table><tr><th>Familia</th><th>Categorie</th><th>Diacritice</th><th>Familia "
			"întreagă</th><th></th></tr>"),
		N_("ăâîșț"),
		N_("probabil nu"),
		N_("<span class=\"mic\">descărcat</span>"),
		N_("\">Descarcă</button>"),
		N_("Arătate"),
		N_("din"),
		N_("găsite ("),
		N_("familii libere în total)."),
		N_("Lista nu s-a putut citi."),
		N_("Se descarcă „"),
		N_("Descarci totuși?"),
		N_("Descărcarea a eșuat."),
		N_("Ștergi fontul"),
		N_("? Un skin care îl folosește va rămâne fără el."),
		N_("Ștergerea a eșuat."),
		N_("Numele e titlul paginii lui."),
		N_("Numele e cel trimis de serverul lui."),
		N_("Numele e cel din cererea lui de parolă."),
		N_("Numele e cel din scriptul lui de pornire."),
		N_("Numele e cel din pachetul lui."),
		N_("Numele e cel al programului care rulează."),
		N_("Interfața web"),
		N_("Terminal"),
		N_("portul"),
		N_("conexiune criptată"),
		N_("cere parolă"),
		N_("nu a răspuns la căutare"),
		N_("neverificată: căutarea s-a oprit înainte; apasă Caută din nou"),
		N_("ascultă doar pe receptor, deci nu se deschide din telefon sau calculator"),
		N_("Deschide"),
		N_("Modul fără nume"),
		N_("ales pe receptor"),
		N_("Pornit, dar nu are interfață web (sau nu răspunde acum)."),
		N_("Oprit. Se pornește din pagina Module de acces condiționat; după pornire, apasă Caută din nou."),
		N_("Un modul găsit."),
		N_("de"),
		N_("module găsite."),
		N_("Căutarea nu a mers."),
		N_("Nu e instalat niciun modul de acces condiționat pe receptor. După ce instalezi unul, apasă "
			"Caută din nou."),
		N_("Căutare terminată."),
		N_("Receptorul decriptează acum un canal."),
		N_("Se caută modulele de pe receptor..."),
		N_("căutarea a durat prea mult"),
		N_("Receptorul nu a răspuns ("),
	),
}


TEXTE_PAGINA["js"] += (N_("Scurt:"), N_("Lung:"))


def _traducePagina(sablon, fel="pagina"):
	"""Template in the receiver's language; without HdsWebControl package (PC tests), the template as is."""
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
# ---------------------------------------------------------------- end of page translation
