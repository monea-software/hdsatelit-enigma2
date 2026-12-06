# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Contractul ECM al temelor pe datele validate ale canalului si politica imaginii."""
from types import SimpleNamespace
import re


def configurare():
	"""Alegere proprie, incarcata si cand lipseste din configuratia veche."""
	from Components.config import config
	if not hasattr(config.usage, "hds_ecm_compact"):
		from Components.config import ConfigYesNo
		config.usage.hds_ecm_compact = ConfigYesNo(default=False)
	return config.usage.hds_ecm_compact


def compact():
	try:
		return configurare().value is True
	except (ImportError, AttributeError):
		return False


def alegeCompact(da):
	if not isinstance(da, bool):
		raise ValueError("Da/Nu")
	el = configurare()
	from Components.config import configfile
	veche = el.value
	try:
		el.value = da
		el.save()
		configfile.save()
	except Exception:
		el.value = veche
		el.save()
		raise
	# Aceeasi notificare ca la ascunderea sursei, fara un timer suplimentar.
	_comun()._ecm_redeseneaza()
	return compact()


def incadreaza(text, incape, semnal=""):
	"""Pastreaza campuri intregi; punctele anunta datele ramase in pagina Acces.
	Nu scurteaza niciodata o eticheta de sursa si nu modifica datele detaliate."""
	C = _comun()
	parts = [p.replace("\n", " ").replace("\r", " ") for p in (text if isinstance(text, (list, tuple)) else [text]) if p]
	tail = [semnal] if semnal else []
	full = C.join(parts + tail)
	if incape(full):
		return full
	for n in range(len(parts) - 1, -1, -1):
		value = C.join(parts[:n] + ["\u2026"] + tail)
		if incape(value):
			return value
	# Pe o caseta neobisnuit de mica, nici semnalul nu incape: omisiune explicita.
	return "\u2026" if incape("\u2026") else ""


def randBara(convertor, text, semnal=""):
	"""Numai randul temei proprii: fontul parametrilor din acelasi panou nativ.
	Masurarea foloseste fontul final, inclusiv rezolutia si marimea textului.
	Cu Nu se restabileste fontul initial; temele terte raman neatinse."""
	C = _comun()
	full = C.join(text) if isinstance(text, (list, tuple)) else text
	from Components.HdsTemaTv import skinAles
	if skinAles() not in ("HDSatelit/skin.xml", "skin.xml"):
		return C.join([full, semnal])
	activ = compact()
	labels = []
	for renderer in getattr(convertor, "downstream_elements", ()):
		inst = getattr(renderer, "instance", None)
		if inst is None or not hasattr(inst, "getFont"):
			continue
		font = inst.getFont()
		if font is None:
			continue
		initial = getattr(renderer, "_hdsEcmFont", None)
		if initial is None or initial[0] is not inst:
			from enigma import gFont
			initial = (inst, gFont(font.family, font.pointSize))
			renderer._hdsEcmFont = initial
		target = initial[1]
		if activ:
			# BarLeft (Clasic) / TechLeft (Pro): acelasi serviciu si acelasi ecran.
			for field in getattr(getattr(convertor, "source", None), "downstream_elements", ()):
				if getattr(field, "_fn", None) not in ("_bar_left", "_tech_left") or getattr(field, "_page", 0):
					continue
				for other in getattr(field, "downstream_elements", ()):
					param = getattr(other, "instance", None)
					if param is not None:
						a, b = param.getParent(), inst.getParent()
						# getParent() poate crea doua invelisuri Python pentru acelasi eWidget.
						pa, pb = getattr(a, "this", None), getattr(b, "this", None)
						if a is b or (pa is not None and pb is not None and int(pa) == int(pb)):
							target = param.getFont() or target
		if (font.family, font.pointSize) != (target.family, target.pointSize):
			inst.setFont(target)
		labels.append(inst)
	if not activ or not labels:
		return C.join([full, semnal])
	from enigma import eLabel, eSize
	def incape(value):
		return all(eLabel.calculateTextSize(label.getFont(), value, eSize(32767, 4096), True).width()
			<= label.size().width() - 4 for label in labels)
	return incadreaza(text, incape, semnal)


def _comun():
	from Components.Converter import HdsCommon
	return HdsCommon


def _cititor():
	try:
		from NavigationInstance import instance
		if instance is not None:
			return _comun().Reader(SimpleNamespace(service=instance.getCurrentService(), navcore=instance), None)
	except (ImportError, AttributeError, RuntimeError):
		pass
	return None


def _ascundeServerul():
	# Adresele si cuvintele de control nu sunt date pentru tema.
	return True


def getCaidData():
	"""Interval, nume/abrevieri si afisarea implicita: metadatele publice ale interfetei."""
	def rand(start, end, name, short, label, visible):
		return hex(start), hex(end), name, short, label, visible
	return (
		rand(256, 511, "Seca", "S", "SECA", True),
		rand(1280, 1535, "Via", "V", "VIA", True),
		rand(1536, 1791, "Irdeto", "I", "IRD", True),
		rand(2304, 2559, "NDS", "Nd", "NDS", True),
		rand(2816, 3071, "Conax", "Co", "CONAX", True),
		rand(3328, 3583, "CryptoW", "Cw", "CRW", True),
		rand(3584, 3839, "PowerVU", "P", "PV", False),
		rand(4096, 4351, "Tandberg", "TB", "TAND", False),
		rand(5888, 6143, "Beta", "B", "BETA", True),
		rand(6144, 6399, "Nagra", "N", "NAGRA", True),
		rand(9728, 9728, "Biss", "Bi", "BiSS", False),
		rand(9984, 10000, "Dre3", "D3", "DRE3", False),
		rand(19168, 19169, "Dre", "D", "DRE", False),
		rand(19178, 19178, "Cryptoguard", "CG", "CG", False),
		rand(19182, 19182, "BulCrypt", "B1", "BUL", False),
		rand(21889, 21889, "BulCrypt", "B2", "BUL", False))


def _numar(value):
	try:
		return int(value, 16) if isinstance(value, str) else int(value)
	except (ValueError, TypeError):
		return -1


def createCurrentCaidLabel(info, currentCaid=None, currentDevice=None):
	if info is None:
		return ""
	from enigma import iServiceInformation as I
	try:
		if info.getInfo(I.sIsCrypted) == 0:
			return "FTA"
		caids = info.getInfoObject(I.sCAIDs) or []
	except (AttributeError, RuntimeError):
		return ""
	caids = [c for c in caids if isinstance(c, int) and 0 < c <= 0xffff]
	if not caids:
		return ""
	C = _comun()
	current = _numar(currentCaid)
	if current not in caids:
		reader = _cititor()
		current = C.ecm_active(reader) if reader is not None else -1
	if current in caids:
		name = C.caid_name(current) or "%04X" % current
		device = GetEcmInfo().createCurrentDevice(currentDevice, False)
		return " / ".join(x for x in (name, device) if x)
	names = []
	for caid in caids:
		name = C.caid_name(caid) or "%04X" % caid
		if name not in names:
			names.append(name)
	return " / ".join(names)


class GetEcmInfo:
	def __init__(self):
		self.textValue = ""
		self._date = ("", "0", "0", "0")
		self._info = {}
		self._randuri = []
		self._semn = ()

	def pollEcmData(self):
		C, reader = _comun(), _cititor()
		info, text, caid, provid, pid, mtime, ref = {}, "", 0, 0, 0, None, ""
		if reader is not None and reader.info() is not None:
			ref = reader.sref()
			from enigma import iServiceInformation as I
			if reader.info().getInfo(I.sIsCrypted) == 0:
				text, info = "FTA", {"using": "fta"}
			elif reader.crypted() and reader.kind() in C.CAM_KINDS:
				date = C.ecm_info()
				active = C._ecm_caid(reader, date)
				if active > 0:
					caid, provid, pid = active, date.get("prov", 0), date.get("pid", 0)
					mtime = date.get("mtime")
					info = {"caid": "%04X" % caid, "provid": "%06X" % provid, "pid": "%04X" % pid}
					parts = [C.ecm_system_name(caid, date)]
					if date.get("ms", -1) >= 0:
						ms = date["ms"]
						parts.append("%d ms" % ms)
						info.update({"msec": str(ms), "ecm time": "%g" % (ms / 1000.0)})
					if date.get("protocol"):
						info["protocol"] = info["using"] = date["protocol"]
						parts.append(date["protocol"])
					if "local" in date:
						info["source"] = info["from"] = "local" if date["local"] else "network"
					# Cititorul este disponibil numai prin alegerea si protectia capturii deja existente.
					sursa = C.ecm_sursa()
					if sursa.get("cititor"):
						info["reader"] = sursa["cititor"]
					if "hops" in sursa:
						info["hops"] = str(sursa["hops"])
					text = C.join(parts)
				else:
					decoder = C.decodor_memorie(reader)
					if decoder.get("kind") == "ci":
						text = C.decodor_nume(decoder)
		data = (text, "%04X" % caid if caid else "0", "%06X" % provid if caid else "0", "%04X" % pid if caid else "0")
		semn = (ref, mtime, data, tuple(sorted(info.items()))) if ref or text or info else ()
		changed = semn != self._semn
		self._semn, self._date, self._info, self.textValue = semn, data, info, text
		self._randuri = ["%s: %s\n" % (key, value) for key, value in sorted(info.items())]
		return changed

	def getEcm(self):
		changed = self.pollEcmData()
		return changed, list(self._randuri)

	def getEcmData(self):
		self.pollEcmData()
		return self._date

	def getInfo(self, member, ifempty=""):
		self.pollEcmData()
		return str(self._info.get(str(member).lower(), ifempty))

	def getText(self):
		return self.getEcmData()

	def createCurrentDevice(self, device, isLong):
		kind = str(device or "").strip().lower()
		match = re.fullmatch(r"(?:/dev)?/(sci|ttyusb)([0-9])", kind)
		if match:
			n = int(match[2]) + 1
			if match[1] == "sci" and n <= 2:
				return ("Card reader %d" if isLong else "CRD %d") % n
			if match[1] == "ttyusb" and n <= 5:
				return ("USB reader %d" if isLong else "USB %d") % n
		if kind in ("emu", "emulator"):
			return "Emulator" if isLong else "EMU"
		if kind in ("const", "constcw"):
			return "Constcw" if isLong else "CCW"
		return ""
