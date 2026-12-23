# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# CIHelper.py: CI module allocation on channels, requested by the CI allocation plugin of other images (06.11.2026, batch module-missing-071).
# The plugin writes for each slot /etc/enigma2/ci<slot>.xml (<ci><slot><id>, <caid id="0x..."/>, <provider name dvbnamespace/>, <service
# name ref/>) and calls cihelper.load_ci_assignment() at boot and load_ci_assignment(force=True) after saving. Here the files are read and
# the rules are given to the CI module via eDVBCIInterfaces.setDescrambleRules(slot, (services, (provider, namespace), caid)), the
# function the image already has (lib/dvb_ci/dvbci.cpp). A missing or corrupted file leaves the slot untouched. Do not throw.
# The image calls load_ci_assignment() at boot (Screens/Ci.py, InitCiConfig), without a plugin.
# Slot turned off (ci<slot>.oprit next to ci<slot>.xml): the kernel does not have slot shutdown, so the slot receives
# a rule that matches no channel (REGULI_OPRIT); the module remains powered and its menu works, but it decodes nothing.
# The user's allocation file remains untouched. New rules are used from the next channel change: the kernel does
# not move a channel already running on another slot (recheckPMTHandlers).
import os
import re
import tempfile
import hashlib
import threading
from xml.etree.ElementTree import parse, fromstring, Element, SubElement, ElementTree

DOSAR = "/etc/enigma2"
LAMEDB = "/etc/enigma2/lamedb"
MAX_LAMEDB_OCTETI = 32 * 1024 * 1024
MAX_REGULI = 512
_REF_DVB = re.compile(r"1:0:(?:[0-9a-fA-F]{1,8}:){8}\Z")
# service 0 never runs: a slot with only this rule receives no channel.
REGULI_OPRIT = (["1:0:0:0:0:0:0:0:0:0:"], [], [])
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff]")
_EDITOR_LOCK = threading.RLock()
_neaplicate = {}
_deGolit = set()  # slots restarted without valid allocations: they receive empty lists once.


class AlocareSchimbata(ValueError):
	pass


class AlocareNeaplicata(RuntimeError):
	def __init__(self, revizie):
		super().__init__("CI")
		self.revizie = revizie


def caidDinText(text):
	"""The CAID written by the user is always hexadecimal."""
	if not isinstance(text, str) or not re.fullmatch(r"(?:0[xX])?[0-9a-fA-F]{1,4}", text.strip()):
		raise ValueError("CAID")
	numar = int(text.strip(), 16)
	if not 0 < numar <= 0xffff:
		raise ValueError("CAID")
	return numar


def refCanal(text):
	"""DVB reference of a channel, without the name added by the bouquet: "1:0:" and the eight service fields. A channel
	from a bouquet with #DESCRIPTION has the name in the reference (eServiceReference::toString, "...:0:0:0::Name"), and
	the kernel compares channels without names; folders, markers, streams, and recordings give ValueError."""
	if not isinstance(text, str) or len(text) > 512:
		raise ValueError("serviciu")
	parti = text.strip().split(":")
	if len(parti) < 11 or parti[0] != "1" or parti[1] != "0" or parti[10] != "":
		raise ValueError("serviciu")
	campuri = parti[2:10]
	if not all(re.fullmatch(r"[0-9a-fA-F]{1,8}", c) for c in campuri):
		raise ValueError("serviciu")
	return "1:0:" + "".join("%X:" % int(c, 16) for c in campuri)


def _text(text, maxim=256):
	if not isinstance(text, str) or not text.strip() or len(text) > maxim or _CONTROL.search(text):
		raise ValueError("text")
	return text.strip()


def valideazaAlocarea(reguli):
	"""Same check for TV and web, before writing."""
	if not isinstance(reguli, dict) or set(reguli) != {"servicii", "furnizori", "caid"}:
		raise ValueError("reguli")
	rezultat = {"servicii": [], "furnizori": [], "caid": []}
	for fel in rezultat:
		if not isinstance(reguli[fel], list) or len(reguli[fel]) > MAX_REGULI:
			raise ValueError("reguli")
	for serviciu in reguli["servicii"]:
		if not isinstance(serviciu, dict) or set(serviciu) != {"ref", "name"}:
			raise ValueError("serviciu")
		ref = refCanal(_text(serviciu["ref"], 512))
		nou = {"ref": ref, "name": _text(serviciu["name"])}
		if not any(s["ref"] == ref for s in rezultat["servicii"]):
			rezultat["servicii"].append(nou)
	for furnizor in reguli["furnizori"]:
		if not isinstance(furnizor, dict) or set(furnizor) != {"name", "namespace"}:
			raise ValueError("furnizor")
		ns = furnizor["namespace"]
		if type(ns) is not int or not 0 <= ns <= 0xffffffff:
			raise ValueError("namespace")
		nou = {"name": _text(furnizor["name"]), "namespace": ns}
		if nou not in rezultat["furnizori"]:
			rezultat["furnizori"].append(nou)
	for caid in reguli["caid"]:
		if type(caid) is not int or not 0 < caid <= 0xffff:
			raise ValueError("CAID")
		if caid not in rezultat["caid"]:
			rezultat["caid"].append(caid)
	return rezultat


def citesteDetalii(slot):
	return citesteEditor(slot)["reguli"]


def citesteEditor(slot):
	"""Rules and revision come from the same file read."""
	if type(slot) is not int or not 0 <= slot < 4:
		raise ValueError("slot")
	cale = os.path.join(DOSAR, "ci%d.xml" % slot)
	with _EDITOR_LOCK:
		try:
			with open(cale, "rb") as fisier:
				continut = fisier.read()
		except FileNotFoundError:
			continut = None
		revizie = hashlib.sha256(b"lipsa" if continut is None else continut).hexdigest()
		reguli = _detalii(continut)
		return {"reguli": reguli, "revizie": revizie, "neaplicata": _neaplicate.get(slot) == revizie}


def _detalii(continut):
	reguli = {"servicii": [], "furnizori": [], "caid": []}
	if continut is None:
		return reguli
	for nod in fromstring(continut).findall("slot"):
		for serviciu in nod.findall("service"):
			ref = serviciu.get("ref", "")
			reguli["servicii"].append({"ref": ref, "name": serviciu.get("name") or ref})
		for furnizor in nod.findall("provider"):
			reguli["furnizori"].append({"name": furnizor.get("name", ""),
				"namespace": _numar(furnizor.get("dvbnamespace"))})
		for caid in nod.findall("caid"):
			reguli["caid"].append(_numar(caid.get("id")))
	return valideazaAlocarea(reguli)


def _verificaRevizie(slot, revizie):
	if not isinstance(revizie, str) or not re.fullmatch(r"[0-9a-f]{64}", revizie):
		raise ValueError("revizie")
	if citesteEditor(slot)["revizie"] != revizie:
		raise AlocareSchimbata("revizie")


def salveazaEditor(slot, reguli, revizie):
	"""An old editor does not replace a newer TV or web save."""
	with _EDITOR_LOCK:
		_verificaRevizie(slot, revizie)
		salveazaAlocarea(slot, reguli)
		return citesteEditor(slot)


def reaplicaAlocarea(slot, revizie):
	"""Retry only applying the saved state, without rewriting the file."""
	with _EDITOR_LOCK:
		_verificaRevizie(slot, revizie)
		if not os.path.isfile(os.path.join(DOSAR, "ci%d.xml" % slot)):
			raise ValueError("reguli")
		_aplicaAlocarea(slot)
		return citesteEditor(slot)


def _verificaSlot(slot):
	if type(slot) is not int or not 0 <= slot < 4:
		raise ValueError("slot")


def _caleOprit(slot):
	return os.path.join(DOSAR, "ci%d.oprit" % slot)


def slotOprit(slot):
	"""The slot receives no channel (turned off from the CI menu or web)."""
	_verificaSlot(slot)
	return os.path.isfile(_caleOprit(slot))


def opresteSlot(slot, oprit):
	"""Stop (stopped=True) or start the slot, without touching user allocations; then new rules are given to the module.
	AlocareNeaplicata when the kernel does not receive them (state remains changed on disk and is applied at boot)."""
	_verificaSlot(slot)
	cale = _caleOprit(slot)
	with _EDITOR_LOCK:
		if oprit:
			if not os.path.isfile(cale):
				fd, temporar = tempfile.mkstemp(prefix=".ci%d-" % slot, suffix=".oprit", dir=DOSAR)
				try:
					with os.fdopen(fd, "wb") as fisier:
						fisier.write(b"oprit\n")
						fisier.flush()
						os.fsync(fisier.fileno())
					os.replace(temporar, cale)
				finally:
					if os.path.exists(temporar):
						os.unlink(temporar)
		else:
			if os.path.isfile(cale):
				os.unlink(cale)
			_deGolit.add(slot)
		_aplicaAlocarea(slot)
		return slotOprit(slot)


def reguliEfective(slot):
	"""Rules given to the kernel for the slot, same at boot, save, retry, and stop/start: stopped slot receives
	nothing; otherwise allocations from ci<slot>.xml. Without a file (or with a corrupted one): None, slot remains
	as is; only after "Start slot" empty lists (automatic module selection), so the stop rule does not remain
	in the kernel."""
	_verificaSlot(slot)
	if slotOprit(slot):
		return tuple(list(x) for x in REGULI_OPRIT)
	reguli = citesteAlocarea(os.path.join(DOSAR, "ci%d.xml" % slot))
	if reguli is None and slot in _deGolit:
		return ([], [], [])
	return reguli


def _aplicaAlocarea(slot):
	try:
		aplicata = cihelper.load_ci_assignment(force=True).get(slot, False)
	except Exception:
		aplicata = False
	if not aplicata:
		revizie = citesteEditor(slot)["revizie"]
		_neaplicate[slot] = revizie
		raise AlocareNeaplicata(revizie)
	_neaplicate.pop(slot, None)


def salveazaAlocarea(slot, reguli):
	"""Atomic write, then existing reload, without reboot."""
	with _EDITOR_LOCK:
		return _scrieAlocarea(slot, reguli)


def _scrieAlocarea(slot, reguli):
	if type(slot) is not int or not 0 <= slot < 4:
		raise ValueError("slot")
	reguli = valideazaAlocarea(reguli)
	radacina = Element("ci")
	nod = SubElement(radacina, "slot")
	SubElement(nod, "id").text = str(slot)
	for serviciu in reguli["servicii"]:
		SubElement(nod, "service", serviciu)
	for furnizor in reguli["furnizori"]:
		SubElement(nod, "provider", {"name": furnizor["name"], "dvbnamespace": "0x%08X" % furnizor["namespace"]})
	for caid in reguli["caid"]:
		SubElement(nod, "caid", {"id": "0x%04X" % caid})
	fd, temporar = tempfile.mkstemp(prefix=".ci%d-" % slot, suffix=".xml", dir=DOSAR)
	try:
		with os.fdopen(fd, "wb") as fisier:
			ElementTree(radacina).write(fisier, encoding="utf-8", xml_declaration=True)
			fisier.flush()
			os.fsync(fisier.fileno())
		os.replace(temporar, os.path.join(DOSAR, "ci%d.xml" % slot))
	finally:
		if os.path.exists(temporar):
			os.unlink(temporar)
	_aplicaAlocarea(slot)
	return reguli


def _canale():
	from enigma import eServiceCenter, eServiceReference
	centru = eServiceCenter.getInstance()
	cerere = '1:7:1:0:0:0:0:0:0:0: (type == 1) || (type == 2) || (type == 17) || (type == 22) || (type == 25) || (type == 31) || (type == 32) ORDER BY name'
	lista = centru.list(eServiceReference(cerere))
	if lista is not None:
		while True:
			ref = lista.getNext()
			if not ref.valid():
				break
			if _REF_DVB.fullmatch(ref.toString()):
				yield centru, ref


def alegeriAlocare(fel, text="", de_la=0, cate=100):
	"""Channels and providers from the receiver list, with small pages on the web."""
	from enigma import iServiceInformation
	if fel not in ("servicii", "furnizori"):
		raise ValueError("fel")
	rezultat, vazute = [], set()
	for centru, ref in _canale():
		info = centru.info(ref)
		if info is None:
			continue
		if fel == "servicii":
			nou = {"ref": ref.toString(), "name": info.getName(ref) or ref.toString()}
			cheie = nou["ref"]
		else:
			nume = info.getInfoString(ref, iServiceInformation.sProvider)
			if not nume:
				continue
			nou = {"name": nume, "namespace": ref.getUnsignedData(4)}
			cheie = (nou["name"], nou["namespace"])
		if cheie not in vazute and text.casefold() in nou["name"].casefold():
			vazute.add(cheie)
			rezultat.append(nou)
			if len(rezultat) > de_la + cate:
				break
	return {"alegeri": rezultat[de_la:de_la + cate], "mai_sunt": len(rezultat) > de_la + cate}


def caidLamedb(cale=None, maxim=MAX_LAMEDB_OCTETI):
	"""{CAID: set of providers} from lamedb (format written by eDVBDB::saveServicelist): each channel's data row has
	"p:provider" and "C:xxxx" (CAIDs added at scan from the CA_identifier descriptor of SDT). Static channel information
	does not give CAIDs in Python (eDVBService::getInfoObject gives only sTransponderData), that's why the file
	is read. Lists from packages usually don't have "C:". Missing, too large, or corrupted file: {}."""
	cale = cale or LAMEDB
	try:
		if os.path.getsize(cale) > maxim:
			return {}
		with open(cale, "r", encoding="utf-8", errors="replace") as fisier:
			text = fisier.read()
	except (IOError, OSError):
		return {}
	text = text.replace("\r", "")
	inceput = text.find("\nservices\n")
	if inceput < 0:
		return {}
	randuri = text[inceput + 10:].split("\n")
	gasite, j = {}, 0
	while j + 2 < len(randuri):
		if randuri[j].startswith("end"):
			break
		date = randuri[j + 2]
		j += 3
		if "C:" not in date:
			continue
		furnizor, caids = "", []
		for camp in date.split(","):
			if camp.startswith("p:"):
				furnizor = camp[2:].strip()
			elif camp.startswith("C:"):
				try:
					caids.append(int(camp[2:6], 16))
				except ValueError:
					pass
		for caid in caids:
			if 0 < caid <= 0xffff:
				gasite.setdefault(caid, set())
				if furnizor:
					gasite[caid].add(furnizor)
	return gasite


def _caidCanalPornit():
	"""(CAIDs from the PMT of the running channel, its provider); ([], "") without a running DVB channel."""
	try:
		import NavigationInstance
		from enigma import iServiceInformation
		serviciu = NavigationInstance.instance.getCurrentService()
		info = serviciu.info() if serviciu is not None else None
		if info is None:
			return [], ""
		caids = info.getInfoObject(iServiceInformation.sCAIDs) or []
		furnizor = info.getInfoString(iServiceInformation.sProvider) or ""
		return [c for c in caids if type(c) is int and 0 < c <= 0xffff], furnizor
	except Exception as e:
		print("[CIHelper] CAID-urile canalului pornit: %r" % (e,))
		return [], ""


def _caidModul(slot):
	"""CAIDs reported by the module (ca_info), empty when the module is not ready."""
	try:
		from enigma import eDVBCIInterfaces
		return [c for c in eDVBCIInterfaces.getInstance().readCICaIds(slot) or [] if type(c) is int and 0 < c <= 0xffff]
	except Exception as e:
		print("[CIHelper] CAID-urile modulului din slotul %d: %r" % (slot, e))
		return []


def _numeSistem(caid):
	try:
		from Components.Converter.HdsCommon import caid_name
		return caid_name(caid) or ""
	except Exception:
		return ""


def caidCunoscute(slot, lamedb=None, pornit=None, modul=None):
	"""CAIDs to choose in the allocation editor (TV and web), so the user doesn't have to type them: those reported
	by the module, those of the running channel, and those from scanned channels. Each: {"caid", "name" (system and
	at most three providers), "module" (reported by module), "now" (has it running channel)}; first module's, then running
	channel's, then by number. running / module: for tests ((caids, provider) and module list)."""
	_verificaSlot(slot)
	gasite = {}

	def pune(caid, furnizori=(), **semne):
		x = gasite.setdefault(caid, {"furnizori": set(), "modul": False, "acum": False})
		x["furnizori"].update(f for f in furnizori if f)
		x.update(semne)

	for caid, furnizori in caidLamedb(lamedb).items():
		pune(caid, furnizori)
	caids, furnizor = pornit if pornit is not None else _caidCanalPornit()
	for caid in caids:
		pune(caid, (furnizor,), acum=True)
	for caid in (modul if modul is not None else _caidModul(slot)):
		pune(caid, modul=True)
	rezultat = []
	for caid, x in gasite.items():
		unici = {}
		for f in sorted(x["furnizori"]):
			unici.setdefault(f.casefold(), f)  # "AB Sat" and "AB SAT" from lamedb: a single name.
		furnizori = sorted(unici.values(), key=lambda f: f.casefold())
		text = ", ".join(furnizori[:3]) + (" +%d" % (len(furnizori) - 3) if len(furnizori) > 3 else "")
		sistem = _numeSistem(caid)
		nume = "%s: %s" % (sistem, text) if sistem and text else (sistem or text)
		rezultat.append({"caid": caid, "name": nume, "modul": x["modul"], "acum": x["acum"]})
	rezultat.sort(key=lambda c: (not c["modul"], not c["acum"], c["caid"]))
	return rezultat


def _numar(text):
	"""0x0b00, 0B00 or 2816 -> 2816; otherwise None."""
	text = (text or "").strip()
	if not text:
		return None
	try:
		if text.lower().startswith("0x"):
			return int(text, 16)
		return int(text)
	except ValueError:
		try:
			return int(text, 16)
		except ValueError:
			return None


def citesteAlocarea(cale):
	"""(services, providers, caid) from a slot's file, in the format required by setDescrambleRules, or None (missing, corrupted)."""
	if not os.path.isfile(cale):
		return None
	try:
		radacina = parse(cale).getroot()
	except Exception as e:
		print("[CIHelper] %s nu se poate citi: %s" % (cale, e))
		return None
	servicii, furnizori, caid = [], [], []
	for slot in radacina.findall("slot"):
		for c in slot.findall("caid"):
			n = _numar(c.get("id"))
			if n is not None and n not in caid:
				caid.append(n)
		for s in slot.findall("service"):
			ref = (s.get("ref") or "").strip()
			if ref and ref not in servicii:
				servicii.append(ref)
		for p in slot.findall("provider"):
			nume = p.get("name") or ""
			ns = _numar(p.get("dvbnamespace"))
			if nume and ns is not None and (nume, ns) not in furnizori:
				furnizori.append((nume, ns))
	return (servicii, furnizori, caid)


class _CIHelper:
	def __init__(self):
		self.incarcat = False

	def load_ci_assignment(self, force=False):
		"""rules from /etc/enigma2/ci<slot>.xml given to each slot; only once, except for force=True."""
		rezultat = {}
		if self.incarcat and not force:
			return rezultat
		self.incarcat = True
		try:
			from enigma import eDVBCIInterfaces
			ci = eDVBCIInterfaces.getInstance()
			sloturi = ci.getNumOfSlots() if ci is not None else 0
		except Exception as e:
			print("[CIHelper] fara modul CI: %s" % e)
			return rezultat
		for slot in range(min(sloturi or 0, 4)):
			try:
				reguli = reguliEfective(slot)
			except Exception as e:
				print("[CIHelper] slotul %d: %s" % (slot, e))
				rezultat[slot] = False
				continue
			if reguli is None:
				continue  # without a file or with a corrupted one: slot remains as is.
			try:
				cod = ci.setDescrambleRules(slot, reguli)
				if cod not in (None, 0):
					raise RuntimeError("CI")
				rezultat[slot] = True
				_deGolit.discard(slot)
				print("[CIHelper] slotul %d: %d canale, %d furnizori, %d CAID" % (slot, len(reguli[0]), len(reguli[1]), len(reguli[2])))
			except Exception as e:
				rezultat[slot] = False
				print("[CIHelper] slotul %d: %s" % (slot, e))
		return rezultat


cihelper = _CIHelper()
