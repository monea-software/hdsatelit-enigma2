# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTranscodareInfo.py: what the receiver can do for transcoding (a channel recoded for phone or tablet), for
# Information > Receiver and processor (Screens/Information.py, HdsReceiverInfo) and for the web page of the same screen
# (HdsWebControl/informatii_web.py reads the screen text).
#
# Only what is known for sure, from two places:
# - model profile (Components/HdsBoxInfoModele.py: transcoding / multitranscoding, from machine conf);
# - driver nodes /proc/stb/encoder/<n>/ (same names as the TransCodingSetup plugin in OE-Alliance: bitrate, framerate,
#   display_format, width, height, video_codec, audio_codec, level, profile), plus vcodec_choices (codecs offered by the
#   encoder) and /dev/bcm_enc0 (Broadcom encoder without /proc nodes). One encoder =
# one /proc/stb/encoder/<n> folder with the bitrate node (like the plugin). Simultaneous sessions: one
# without multitranscoding; with it, as many as encoders, only when the driver shows more (otherwise not written). "No hardware encoder" only when certain (profile
# does not declare transcoding and driver does not show an encoder); what is unknown is not written. Current values
# (bitrate, resolution, framerate) are those written by the plugin or transcoding service in
# encoder 0 nodes. The file imports nothing from enigma2 on load: PC tests provide /proc root and profile.

import os

PROC = "/proc/stb/encoder"
DEV = "/dev/bcm_enc0"


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _citeste(cale, n=256):
	try:
		with open(cale, "r") as f:
			return " ".join(f.read(n).split())
	except Exception:
		return ""


def _profilModel():
	"""Receiver profile from HdsBoxInfoModele ({} when unknown)."""
	try:
		from Components.SystemInfo import SystemInfo
		mb = SystemInfo.get("machinebuild") or ""
		from Components.HdsBoxInfoModele import valori
		return valori(mb)
	except Exception:
		return {}


def codoare(proc=PROC):
	"""Encoder folder names (["0", "1"]): those with the bitrate node, in order."""
	try:
		nume = sorted(os.listdir(proc))
	except Exception:
		return []
	return [n for n in nume if os.path.isdir(os.path.join(proc, n)) and os.path.exists(os.path.join(proc, n, "bitrate"))]


def capabilitati(proc=PROC, dev=DEV, profil=None):
	"""{"has": True/False/None, "multi": True/False/None, "encoders": n, "sessions": n or None, "codecs": [..],
	"resolution": "1280x720" or "", "format": "720p" or "", "bitrate": bits/s or None, "framerate": frames/s or None}."""
	profil = _profilModel() if profil is None else (profil or {})
	cunoscut = bool(profil)
	lista = codoare(proc)
	placa = bool(lista) or os.path.isdir(os.path.join(proc, "0")) or os.path.exists(dev)
	declarat = bool(profil.get("transcoding") or profil.get("multitranscoding"))
	if placa and (declarat or not cunoscut):
		are = True
	elif not placa and not declarat and (cunoscut or not os.path.exists(proc)):
		are = False
	else:
		are = None
	rez = {"are": are, "multi": None, "codoare": len(lista), "sesiuni": None, "codecuri": [], "rezolutie": "",
		"format": "", "debit": None, "cadre": None}
	if are is not True:
		return rez
	if cunoscut:
		rez["multi"] = bool(profil.get("multitranscoding"))
	elif lista:
		rez["multi"] = len(lista) > 1
	# simultaneous sessions: one without multitranscoding; with it, as many as encoders, only when the driver shows more (a single multitranscoding
	# node in profile does not say how many sessions it supports: not written)
	if lista and not rez["multi"]:
		rez["sesiuni"] = 1
	elif len(lista) > 1:
		rez["sesiuni"] = len(lista)
	baza = os.path.join(proc, lista[0] if lista else "0")
	rez["codecuri"] = [c for c in _citeste(os.path.join(baza, "vcodec_choices")).split() if c]
	w, h = _citeste(os.path.join(baza, "width")), _citeste(os.path.join(baza, "height"))
	if w.isdigit() and h.isdigit() and int(w) > 0 and int(h) > 0:
		rez["rezolutie"] = "%sx%s" % (int(w), int(h))
	rez["format"] = _citeste(os.path.join(baza, "display_format"), 32)
	for cheie, nod in (("debit", "bitrate"), ("cadre", "framerate")):
		v = _citeste(os.path.join(baza, nod), 32)
		try:
			v = int(v)
		except ValueError:
			continue
		if v > 0:
			rez[cheie] = v
	return rez


def _debitText(biti):
	if biti >= 1000000:
		t = ("%.1f" % (biti / 1000000.0)).rstrip("0").rstrip(".")
		return "%s Mbps" % t.replace(".", ",")
	return "%d kbps" % (biti // 1000)


def _cadreText(v):
	# node gives framerate per 1000 seconds (25000 = 25 fps, 23976 = 23.976 fps)
	t = ("%.3f" % (v / 1000.0)).rstrip("0").rstrip(".")
	return "%s fps" % t.replace(".", ",")


def randuri(cap=None):
	"""[(label, value)] for the "Transcoding to phone or tablet" section (screen and web)."""
	cap = capabilitati() if cap is None else cap
	da, nu = _t("Da"), _t("Nu")
	if cap["are"] is None:
		return [(_t("Transcodare"), _t("Necunoscut"))]
	if cap["are"] is False:
		return [(_t("Transcodare"), _t("Nu are codor hardware"))]
	r = [(_t("Transcodare"), da)]
	if cap["multi"] is not None:
		r.append((_t("Multitranscodare"), da if cap["multi"] else nu))
	if cap["codoare"]:
		r.append((_t("Codoare hardware"), "%d" % cap["codoare"]))
	if cap["sesiuni"]:
		r.append((_t("Sesiuni deodată"), "%d" % cap["sesiuni"]))
	if cap["codecuri"]:
		r.append((_t("Codecuri video"), ", ".join(c.upper().replace("H264", "H.264").replace("H265", "H.265")
			for c in cap["codecuri"])))
	acum = [x for x in (cap["rezolutie"] or cap["format"], _debitText(cap["debit"]) if cap["debit"] else "",
		_cadreText(cap["cadre"]) if cap["cadre"] else "") if x]
	if acum:
		r.append((_t("Reglajul de acum"), " · ".join(acum)))
	return r
