# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsInfoTehnice.py: technical data of the played channel, in the form required by external skins (HdsConvertoareStraine
# uses it). Source: session.CurrentService. Texts come from the image converter (Components/Converter/HdsInfo.py)
# and from HdsCommon, so they are the same as in the HDSatelit skin bars, in the receiver's
#   language. Arguments: ResolutionString image size, type and frames: "1920x1080i 25" (HdsInfo's Resolution
#   type); ServiceInfo channel signs on one line: UHD / FHD / HD / SD, 16:9 or 4:3, HDR, video codec, 5.1,
#                     teletext, subtitles, HbbTV (sign labels from image bars); CryptoBar
#   channel access systems, the one currently decrypting first ("Irdeto / Nagravision +2"), same text as the
#                     access page from the second bar (HdsCommon.access_head); All three lines:
#   access (like CryptoBar, plus CAID and response time when known, like CryptoInfo); image and sound
#                     (codec, size, format, sound); reception (like TechLeft). Regarding access, nothing extra
# is shown beyond what the image already shows. Any other argument goes to HdsInfo. It is re-read at
# service events, like HdsInfo; CryptoBar and All also every 2 seconds while visible (the system used is found
# after the first decoding response). It loads only when a skin requests it.

import time

from Components.Converter.Converter import Converter
from Components.Converter.HdsInfo import HdsInfo, M_VIDEO, EV_HBB
from Components.Converter.Poll import Poll

try:
	from Components.Converter import HdsCommon as C
except Exception:
	C = None

# argument -> method; those with access are also re-read every 2 seconds.
TIPURI_TEHNICE = {
	"ResolutionString": "_hds_rezolutie",
	"ServiceInfo": "_hds_semne",
	"CryptoBar": "_hds_acces",
	"All": "_hds_toate",
}
CU_ACCES = ("_hds_acces", "_hds_toate")
POLL_ACCES_MS = 2000


class HdsInfoTehnice(Poll, HdsInfo):
	def __init__(self, arg):
		nume = str(arg or "").split(",")[0].strip()
		fn = TIPURI_TEHNICE.get(nume)
		# new types: events of an HdsInfo video type (start, info, image) and HbbTV (its sign).
		HdsInfo.__init__(self, "TechRight" if fn else arg)
		Poll.__init__(self)
		if fn:
			self._fn, self._isbool, self._mask, self._opts = fn, False, M_VIDEO | EV_HBB, ()
			if fn in CU_ACCES:
				self.poll_interval = POLL_ACCES_MS
				self.poll_enabled = True

	def changed(self, what):
		if what and what[0] == self.CHANGED_POLL:
			if self._fn in CU_ACCES:
				self._val = None
				Converter.changed(self, what)
			return
		HdsInfo.changed(self, what)

	def doSuspend(self, suspended):
		# 2-second clock for access types (Poll) and timer for time types passed to HdsInfo.
		Poll.doSuspend(self, suspended)
		HdsInfo.doSuspend(self, suspended)

	def destroy(self):
		try:
			Poll.destroy(self)
		except Exception:
			pass
		HdsInfo.destroy(self)

	# ------------------------------------------------------------ texts

	def _hds_rezolutie(self, r):
		return self._resolution(r)

	def _hds_semne(self, r):
		if r.info() is None:
			return u""
		semne = []
		for cond, cheie in (("_is_uhd", "flag_uhd"), ("_is_fhd", "flag_fhd"), ("_is_hd", "flag_hd"), ("_is_sd", "flag_sd")):
			if getattr(self, cond)(r):
				semne.append(C.tr(cheie))
				break
		if self._is_169(r):
			semne.append(C.tr("flag_169"))
		elif self._is_43(r):
			semne.append(u"4:3")
		if self._is_hdr(r):
			semne.append(C.tr("flag_hdr"))
		semne.append(self._video_codec(r))
		for cond, cheie in (("_is_51", "flag_51"), ("_has_txt", "flag_txt"), ("_has_sub", "flag_sub"),
				("_has_hbbtv", "flag_hbbtv")):
			if getattr(self, cond)(r):
				semne.append(C.tr(cheie))
		return C.join(semne)

	def _hds_acces(self, r):
		if r.info() is None:
			return u""
		return C.access_head(r)

	def _hds_raspuns(self, r):
		"""CAID and current decoding response time (like CryptoInfo,ShortInfo), only when it belongs to the channel."""
		caid = C.ecm_active(r)
		if caid <= 0:
			return u""
		d = C.ecm_info()
		ms = d.get("ms", -1) if 0.0 <= time.time() - d.get("mtime", 0.0) <= C.ECM_FRESH_S else -1
		return C.join([u"CAID %04X" % caid, (u"%d ms" % ms) if ms >= 0 else u""])

	def _hds_toate(self, r):
		if r.info() is None:
			return u""
		acces = C.join([self._hds_acces(r), self._hds_raspuns(r)])
		imagine = C.join([self._video_codec(r), self._resolution(r), self._format(r), self._audio(r)])
		return u"\n".join([acces, imagine, self._tech_left(r)])
