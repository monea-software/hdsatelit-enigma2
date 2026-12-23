# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsRecuperare.py - the folder where Maintenance Mode (the Amiko updater from p7) searches for the image on the USB stick.
#
# Internal memory is NOT read: nothing here opens anything from /dev or touches p6 (deviceinfo). The path
# is CALCULATED exactly as showiframe calculates it (Dinobot binary, md5 bb955c2a6eb937c97283da0e031b3b27, function
# box_upd_default at 0x29c84). At each boot, showiframe (update_box_type, 0x2a5a8) reads the "BOX_TYPE:<type>
# UPD_PATH:<path>" tag from p6 and rewrites it if it differs from what it calculates. The Amiko loader in
# Maintenance Mode reads the same tag and searches for the image on the stick in <path> (from console:
# "get_dev_update_info ... {2 u57 ---------- /amiko/viper4kv20}", then
# "Searching image files in /newroot//amiko/viper4kv20").
#
# Order from binary:
#   1. /proc/stb/info/upd_path: if read() gives MORE than 1 byte, path = content until the first \n (if not,
#      until the first \r) and the name is no longer read. The file is written by /etc/init.d/loadmodules (Dinobot
#      package) from "imagedir=" in /usr/lib/enigma.info. The HDSatelit image does not have enigma.info, so there
#      is only "\n" there (an image that has it empty ends up like that at "/'e2/update'").
#   2. otherwise FILE /etc/hostname (not the name from the kernel), at most 64 bytes, cut the same way, searched
#      EXACTLY (uppercase and lowercase, spaces) in the fixed table below. A name not in the table, or a missing
#      /etc/hostname, gives an EMPTY path, and showiframe then writes an empty "UPD_PATH:" in p6. What the Amiko
#      loader does with an empty path is unproven. What
# is above comes from disassembling the binary (radare2). EMPTY
# TAG: in step 2 the binary copies the name without a terminator into an uncleared stack buffer (0x29e64-0x29ef0), so the match
# depends on what was on the stack. On 0.7.0 (V20) after the name, there was garbage at each boot (console: "box_hostname
# is viper4kv20J7jjj"), the path came out empty and the tag was rewritten with an empty "UPD_PATH:". With an empty tag, Maintenance
# Mode searches in /dinobot/<BOX_TYPE> (console: "Searching image files in /newroot/dinobot/u57/"). When the path comes
# from the name table (or is not found), `rezerva` = /dinobot/<type>: the image is placed on the stick in both folders.
#
# Folder from model rules: /etc/hdsatelit-model (written during image build) can have "upd_path=", the folder chosen for the
# model (on Viper 4K V20 even the path from the table for viper4kv20). enigma2.sh puts it in /proc/stb/info/upd_path
# before showiframe, so at step 1 the path comes from there and the source is shown as "model rules". The order above
# remains unchanged (that's how showiframe calculates): if the buffer remained empty (a rules file without a field, a
# driver without a node), the path still comes from the table by name, and the folder from the rules is shown only as the
# expected one.
#
# First Amiko Viper 4K (V10, 0.6.3; Components/HdsPlatforma.py): its showiframe (Amiko) writes no label, the driver has
# no /proc/stb/info/upd_path, and recovery is different: the manufacturer's recovery archive (<data>_recovery_emmc.zip,
# with usb_update.bin), placed on the stick according to its instructions. That is why on V10 seAplica() is false
# (nothing about Maintenance Mode), and Receiver Information shows randuriV10().

import os

try:
	_
except NameError:
	def _(text):
		return text

# (name from /etc/hostname, path written in p6), in the order of comparisons in box_upd_default.
# "dinobot4kpro" appears twice in the binary; the second comparison is never reached.
TABEL_NUME = (
	(b"anadol4k", b"/dinobot/u5"),
	(b"dinobot4k", b"/dinobot/u5"),
	(b"anadol4kv2", b"/dinobot/u51"),
	(b"anadol4kcombo", b"/dinobot/u51"),
	(b"protek4kx1", b"/dinobot/u51"),
	(b"dinobot4kplus", b"/dinobot/u52"),
	(b"dinobot4kmini", b"/dinobot/u53"),
	(b"arivaatvcombo", b"/dinobot/u532"),
	(b"arivaatvtt", b"/dinobot/u533"),
	(b"dinobot4kpro", b"/dinobot/u54"),
	(b"hitube4k", b"/dinobot/u55"),
	(b"iziboxone4k", b"/dinobot/u55"),
	(b"jdhdduo", b"/dinobot/u42"),
	(b"spycatminiv2", b"/dinobot/u42"),
	(b"anadolprohd5", b"/dinobot/u42"),
	(b"iziboxecohd", b"/dinobot/u42"),
	(b"turing", b"/dinobot/u43"),
	(b"dinobot4kpro", b"/dinobot/u54"),
	(b"axashistwin", b"/axas/axashistwin"),
	(b"axashis4kcombo", b"/axas/axascombo"),
	(b"axashis4kcomboplus", b"/axas/axascomboplus"),
	(b"axashisc4k", b"/axas/axasc4k"),
	(b"viper4kv20", b"/amiko/viper4kv20"),
	(b"vipers", b"/amiko/vipers"),
)

# the name with which the image exits the build on Amiko Viper 4K V20 (base-files: hostname = "${MACHINEBUILD}")
NUME_VIPER4KV20 = "viper4kv20"

SURSA_UPD_PATH = "upd_path"
SURSA_REGULI = "reguli"
SURSA_NUME = "hostname"
SURSA_NECUNOSCUTA = "necunoscut"

# model rules (same path as in Components/HdsPazaModel.FISIER_REGULI), relative to root
FISIER_REGULI = "etc/hdsatelit-model"
_CARACTERE_DOSAR = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_./-")
# The binary name does not prove the board family: it exists on other receivers too.
MASINI_DINOBOT = tuple(_nume.decode("ascii") for _nume, _cale in TABEL_NUME) + (
	"viper4kv30", "viper4kv40", "u5", "u51", "u52", "u53", "u532", "u533",
	"u54", "u55", "u42", "u43", "u57", "u571")
MASINI_OCTAGON = ("sf8008", "sf8008m")


def _citeste(cale, maxim):
	"""the bytes read (at most `maximum`, a single read, as in the binary) or None if the file does not open"""
	try:
		with open(cale, "rb") as f:
			return f.read(maxim)
	except (IOError, OSError):
		return None


def _taie(date):
	"""as in the binary: up to the first \\n, if not then up to the first \\r, otherwise everything; then strcmp stops at NUL"""
	i = date.find(b"\n")
	if i < 0:
		i = date.find(b"\r")
	if i >= 0:
		date = date[:i]
	return date.split(b"\0", 1)[0]


def _text(date):
	return date.decode("utf-8", "replace")


def _vizibil(text):
	"""for the screen: control characters are written as \\r, \\t or \\xNN. Otherwise, an /etc/hostname written with CRLF would
	display "viper4kv20" (with an invisible \\r) and it would seem that the correct name is not known."""
	rez = []
	for ch in text or "":
		if ch == "\r":
			rez.append("\\r")
		elif ch == "\t":
			rez.append("\\t")
		elif ord(ch) < 32 or ord(ch) == 127:
			rez.append("\\x%02x" % ord(ch))
		else:
			rez.append(ch)
	return "".join(rez)


def dosarDinReguli(radacina="/"):
	""""upd_path=" from the model rules (first line with the key, like the guard in enigma2.sh), or "" if missing
	or not a safe path (/ at the beginning, only letters, digits, _ . / -, max 60 characters). Never throws."""
	date = _citeste(os.path.join(radacina, FISIER_REGULI), 16384)
	if not date:
		return ""
	for rand in _text(date).splitlines():
		rand = rand.strip()
		if rand.startswith("#") or "=" not in rand:
			continue
		cheie, valoare = rand.split("=", 1)
		if cheie.strip() != "upd_path":
			continue
		valoare = valoare.strip()
		if valoare.startswith("/") and len(valoare) <= 60 and all(ch in _CARACTERE_DOSAR for ch in valoare):
			return valoare
		return ""
	return ""


def calculeaza(radacina="/"):
	"""What showiframe would write in p6 at its next boot. Returns a dict:
	boxtype (text), path (text, "" = unknown), source (SOURCE_*), name (text from /etc/hostname or
	None), rules (folder from model rules, "" if missing). Never throws."""
	def c(rel):
		return os.path.join(radacina, rel)
	boxtype = _citeste(c("proc/stb/info/boxtype"), 32)
	rez = {
		"boxtype": _text(_taie(boxtype)) if boxtype else "",
		"cale": "",
		"sursa": SURSA_NECUNOSCUTA,
		"nume": None,
		"reguli": dosarDinReguli(radacina),
		"rezerva": "",
	}
	if rez["boxtype"] and all(ch in _CARACTERE_DOSAR for ch in rez["boxtype"]):
		# EMPTY LABEL (above): until it is known that it is not empty, and the folder that Maintenance Mode takes then
		rez["rezerva"] = "/dinobot/" + rez["boxtype"]
	upd = _citeste(c("proc/stb/info/upd_path"), 64)
	if upd is not None and len(upd) > 1:
		rez["cale"] = _text(_taie(upd))
		rez["sursa"] = SURSA_REGULI if rez["reguli"] and rez["cale"] == rez["reguli"] else SURSA_UPD_PATH
		rez["rezerva"] = ""   # the path given in the buffer is taken by showiframe as is (without the stack buffer)
		return rez
	nume = _citeste(c("etc/hostname"), 64)
	if nume is None:
		return rez
	nume = _taie(nume)
	rez["nume"] = _text(nume)
	for n, cale in TABEL_NUME:
		if nume == n:
			rez["cale"] = _text(cale)
			rez["sursa"] = SURSA_NUME
			break
	return rez


def dosarePeStick(info):
	"""The folders on the stick where the image must be placed for Maintenance Mode to find it: the calculated one and,
	when the label can be empty, the reserve one (EMPTY LABEL, above). No duplicates, in this order."""
	rez = []
	for cale in (info.get("cale"), info.get("rezerva")):
		d = dosarPeStick(cale)
		if d and d not in rez:
			rez.append(d)
	return rez


def dosarPeStick(cale):
	"""'/amiko/viper4kv20' -> 'amiko/viper4kv20/' (this is how it is written on the stick, relative to its root); '' remains ''"""
	cale = (cale or "").strip("/")
	return cale + "/" if cale else ""


def esteV10(radacina="/"):
	"""True on the first Amiko Viper 4K (Components/HdsPlatforma.py); False also when the module cannot be loaded"""
	try:
		try:
			from Components import HdsPlatforma
		except ImportError:      # PC tests load the file alone
			import importlib.util
			spec = importlib.util.spec_from_file_location("HdsPlatforma", os.path.join(os.path.dirname(
				os.path.abspath(__file__)), "HdsPlatforma.py"))
			HdsPlatforma = importlib.util.module_from_spec(spec)
			spec.loader.exec_module(HdsPlatforma)
		return HdsPlatforma.esteV10(None if radacina in ("", "/") else radacina)
	except Exception:
		return False


def esteNand(radacina="/"):
	"""True on receivers with NAND memory (storage=nand in model rules; Vu+ Solo SE, from 0.7.0): there is no Maintenance
	Mode there, nor its label; the image is written from the stick by the receiver's bootloader
	(CFE). Never throws."""
	date = _citeste(os.path.join(radacina, FISIER_REGULI), 16384)
	if not date:
		return False
	for rand in _text(date).splitlines():
		rand = rand.strip()
		if rand.startswith("#") or "=" not in rand:
			continue
		cheie, valoare = rand.split("=", 1)
		if cheie.strip() == "stocare":
			return valoare.strip() == "nand"
	return False


def seAplica(radacina="/"):
	"""True only for known Dinobot models, with the updater present."""
	return os.path.exists(os.path.join(radacina, "usr/bin/showiframe")) and \
		modelRecuperare(radacina) in MASINI_DINOBOT and not esteNand(radacina)


def modelRecuperare(radacina="/"):
	"""The model from the image rules, then from the driver. The hostname does not choose the recovery."""
	date = _citeste(os.path.join(radacina, FISIER_REGULI), 16384)
	for rand in _text(date or b"").splitlines():
		cheie, sep, valoare = rand.strip().partition("=")
		if sep and cheie.strip() == "machinebuild" and valoare.strip():
			return valoare.strip()
	placa = _citeste(os.path.join(radacina, "proc/stb/info/boxtype"), 256)
	return _text(placa or b"").strip()


def randuriEcran(radacina="/"):
	"""Same recovery on TV and in web, according to the receiver model."""
	model = modelRecuperare(radacina)
	if model in MASINI_OCTAGON:
		return [_("Recuperare prin Recovery From USB (stick USB):"),
			_("  Dosar pe stick:           %s") % ("octagon/%s/" % model),
			_("  Ține apăsat Standby pe receptor la pornire, apoi alege Recovery From USB.")]
	if seAplica(radacina):
		return randuriInformatii(calculeaza(radacina), model=model)
	if model == "viper4k":
		return randuriV10()
	return []


def randuriV10():
	"""The rows for the Receiver Information screen on the first Amiko Viper 4K (V10)"""
	return [_("Recuperare cu un stick USB:"),
		_("  Pe acest receptor se folosește arhiva de recuperare a producătorului"),
		_("  (fișierul …_recovery_emmc.zip, cu usb_update.bin), după instrucțiunile lui.")]


def randuriInformatii(info, model=None):
	"""The rows for the Receiver Information screen, from the result of calculeaza()"""
	l = [_("Recuperare prin Maintenance Mode (stick USB):")]
	dosar = dosarPeStick(info.get("cale"))
	reguli = info.get("reguli") or ""
	rezerva = dosarPeStick(info.get("rezerva"))
	if rezerva and rezerva != dosar:
		l.append(_("  Pune imaginea pe stick în: %s") % "  ".join(_vizibil(d) for d in dosarePeStick(info)))
	if dosar:
		l.append(_("  Dosar pe stick:           %s") % _vizibil(dosar))
		if info.get("sursa") == SURSA_REGULI:
			l.append(_("  Stabilit după:            regulile modelului (/etc/hdsatelit-model), la pornire"))
		elif info.get("sursa") == SURSA_UPD_PATH:
			l.append(_("  Stabilit după:            /proc/stb/info/upd_path, la pornire"))
		else:
			l.append(_("  Stabilit după:            numele receptorului „%s”, la pornire") % _vizibil(info.get("nume")))
		if reguli and dosarPeStick(reguli) != dosar:
			l.append(_("  Atenție: regulile modelului cer dosarul %s.") % _vizibil(dosarPeStick(reguli)))
		return l
	l.append(_("  Dosar pe stick:           necunoscut"))
	if info.get("sursa") == SURSA_UPD_PATH:
		l.append(_("  Atenție: /proc/stb/info/upd_path nu dă nicio cale."))
	elif info.get("nume") is None:
		l.append(_("  Atenție: lipsește numele receptorului (/etc/hostname)."))
	else:
		l.append(_("  Atenție: numele receptorului %s nu e cunoscut de actualizator.") %
			_vizibil(info.get("nume")))
	l.append(_("  De la următoarea pornire a interfeței sau a receptorului, Maintenance Mode poate să nu mai găsească imaginea pe stick."))
	if reguli:
		l.append(_("  Atenție: regulile modelului cer dosarul %s.") % _vizibil(dosarPeStick(reguli)))
	elif info.get("boxtype") == "u57" and model in (None, "viper4kv20"):
		l.append(_("  Pe Amiko Viper 4K V20 numele receptorului trebuie să fie %s.") % NUME_VIPER4KV20)
	return l


def textConfirmare(info):
	"""A phrase for the final confirmation before the actual write"""
	dosare = dosarePeStick(info)
	if len(dosare) > 1:
		return _("Pentru recuperare, pune imaginea pe stick în dosarele %s și %s.") % (_vizibil(dosare[0]),
			_vizibil(dosare[1]))
	dosar = dosarPeStick(info.get("cale"))
	if dosar:
		return _("Pentru recuperare, Maintenance Mode caută imaginea pe stick în dosarul %s.") % _vizibil(dosar)
	if dosare:
		return _("Pentru recuperare, Maintenance Mode caută imaginea pe stick în dosarul %s.") % _vizibil(dosare[0])
	return _("Atenție: dosarul de recuperare de pe stick nu se poate afla (vezi Informații Receptor).")
