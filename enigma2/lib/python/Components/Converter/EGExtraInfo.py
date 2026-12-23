# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# EGExtraInfo: the converter requested by themes written for other Enigma2 images (12 themes from feeds, 62 of uses; Premium-FHD
# requests it in the channel bar with E-C-N). The types, system table, and bar colors are those of the GPL-2.0 converter
# with the same name from a public enigma2 (lib/python/Components/Converter/EGExtraInfo.py; authors' note: "Based on PliExtraInfo,
# recoded by meo"). Data comes from what the image knows about decoding (Components/HdsEcm.py via HdsCommon.ecm_info),
# not from /tmp/ecm.info; addresses, readers, and ports are never shown. A value we do not know remains empty.
#
# Types (text): CamName, NetInfo, EcmInfo, E-C-N, CryptoBar; (boolean): CryptoCaid<System>Available and
# CryptoCaid<System>Selected, with <System> = Seca, Via, Irdeto, NDS, Conax, CryptoW, Beta, Nagra, Biss, Dre.
import time

from enigma import iServiceInformation
from Components.Converter.Converter import Converter
from Components.Converter.Poll import Poll
from Components.Element import cached

try:
	from Components.Converter import HdsCommon as C
except Exception:
	C = None

# (from, to, name, letter in the bar), as in the original converter.
CAID_DATA = (
	(0x1700, 0x17ff, "Beta", "B"),
	(0x600, 0x6ff, "Irdeto", "I"),
	(0x100, 0x1ff, "Seca", "S"),
	(0x500, 0x5ff, "Via", "V"),
	(0x1800, 0x18ff, "Nagra", "N"),
	(0x4ae0, 0x4ae1, "Dre", "D"),
	(0xd00, 0xdff, "CryptoW", "CW"),
	(0x900, 0x9ff, "NDS", "ND"),
	(0xb00, 0xbff, "Conax", "CO"),
	(0x2600, 0x2600, "Biss", "BI"),
)
_LITERA = dict((nume, litera) for _a, _b, nume, litera in CAID_DATA)
# bar colors (enigma2 \c codes): the system that decodes, those in the channel, the others.
CULOARE_ALES = "\\c0000??00"
CULOARE_CANAL = "\\c00????00"
CULOARE_ALTUL = "\\c007?7?7?"
CULOARE_SFARSIT = "\\c00??????"
# protocols that decode alone, without a card and without a network (in the module response, "internal" is the receiver's
# card reader, so Card; HdsEcm.PROTOCOALE_LOCALE).
_EMU = ("emu", "constcw")


def ecmProaspat():
	"""Dictionary of the last decoding (HdsEcm.stare), only if fresh (HdsCommon.ECM_FRESH_S), otherwise {}."""
	if C is None:
		return {}
	try:
		d = C.ecm_info() or {}
		if d.get("caid", -1) <= 0:
			return {}
		if not 0.0 <= time.time() - d.get("mtime", 0.0) <= C.ECM_FRESH_S:
			return {}
		return d
	except Exception:
		return {}


def _inSistem(caid, intrare):
	return isinstance(caid, int) and intrare[0] <= caid <= intrare[1]


def _tr(cheie, implicit):
	try:
		return C.tr(cheie) if C is not None else implicit
	except Exception:
		return implicit


class EGExtraInfo(Poll, Converter, object):
	def __init__(self, type):
		Converter.__init__(self, type)
		Poll.__init__(self)
		self.type = type
		self.poll_interval = 1000
		self.poll_enabled = True
		self.caid_data = CAID_DATA

	def _info(self):
		try:
			service = self.source.service
			return service and service.info()
		except Exception:
			return None

	@staticmethod
	def _criptat(info):
		try:
			return bool(info) and info.getInfo(iServiceInformation.sIsCrypted) == 1
		except Exception:
			return False

	@staticmethod
	def _caidsCanal(info):
		try:
			return [c for c in (info.getInfoObject(iServiceInformation.sCAIDs) or ()) if isinstance(c, int)]
		except Exception:
			return []

	@staticmethod
	def get_caName():
		if C is None:
			return ""
		try:
			return C.access_module_name() or ""
		except Exception:
			return ""

	def GetEcmInfo(self):
		"""What the image knows about decoding, with the original converter keys (without addresses and readers)."""
		d = ecmProaspat()
		caid = d.get("caid", 0)
		prov = d.get("prov", -1)
		furnizor = ("%06X" % prov) if isinstance(prov, int) and prov > 0 else ""
		if d.get("prov_name"):
			furnizor = (furnizor + " " + d["prov_name"]).strip()
		return {
			"caid": "0x%04X" % caid if caid > 0 else "0x00",
			"pid": ("%04X" % d["pid"]) if d.get("pid", 0) > 0 else "",
			"provider": furnizor,
			"ecm_time": ("%d" % d["ms"]) if d.get("ms", -1) >= 0 else "",
			"protocol": d.get("protocol") or "",
			"local": d.get("local"),
		}

	@cached
	def getText(self):
		info = self._info()
		if not info:
			return ""
		criptat = self._criptat(info)
		if self.type == "CamName":
			return self.get_caName()
		if self.type == "CryptoBar":
			return self._bara(info)
		if self.type == "E-C-N":
			if not criptat:
				return "Fta"
			d = ecmProaspat()
			if not d:
				return ""
			if (d.get("protocol") or "").lower() in _EMU:
				return "Emulator"
			if d.get("local") is True:
				return "Card"
			if d.get("local") is False:
				return "Network"
			return ""
		if not criptat:
			return ""
		data = self.GetEcmInfo()
		if data["caid"] == "0x00":
			return ""
		if self.type == "EcmInfo":
			parti = ["CAID %s" % data["caid"][2:]]
			if data["provider"]:
				parti.append("%s: %s" % (_tr("provider", "Provider"), data["provider"]))
			return "     ".join(parti)
		if self.type == "NetInfo":
			parti = []
			if data["ecm_time"]:
				parti.append("%s: %s ms" % (_tr("ecm_time", "ECM time"), data["ecm_time"]))
			if data["pid"]:
				parti.append("PID: %s" % data["pid"])
			if data["protocol"]:
				parti.append("%s: %s" % (_tr("ecm_protocol", "Protocol"), data["protocol"]))
			if data["local"] is not None:
				parti.append(_tr("ecm_local", "local") if data["local"] else _tr("ecm_net", "over the network"))
			return "   ".join(parti)
		return ""

	text = property(getText)

	def _bara(self, info):
		ales = ecmProaspat().get("caid", -1) if self._criptat(info) else -1
		canal = self._caidsCanal(info)
		res = []
		for intrare in CAID_DATA:
			if _inSistem(ales, intrare):
				culoare = CULOARE_ALES
			elif any(_inSistem(c, intrare) for c in canal):
				culoare = CULOARE_CANAL
			else:
				culoare = CULOARE_ALTUL
			res.append(culoare + intrare[3])
		return " ".join(res) + CULOARE_SFARSIT

	@cached
	def getBool(self):
		info = self._info()
		if not info or not self.type.startswith("CryptoCaid"):
			return False
		rest = self.type[len("CryptoCaid"):]
		if rest.endswith("Available"):
			nume, ales = rest[:-len("Available")], False
		elif rest.endswith("Selected"):
			nume, ales = rest[:-len("Selected")], True
		else:
			return False
		litera = _LITERA.get(nume)
		if litera is None or not self._criptat(info):
			return False
		for intrare in CAID_DATA:
			if intrare[3] != litera:
				continue
			if ales:
				return _inSistem(ecmProaspat().get("caid", -1), intrare)
			return any(_inSistem(c, intrare) for c in self._caidsCanal(info))
		return False

	boolean = property(getBool)
