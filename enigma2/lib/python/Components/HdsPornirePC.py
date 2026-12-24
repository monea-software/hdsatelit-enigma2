# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPornirePC.py (PCX1112B, 11.12.2026): PC boot on HD Satelit OS (x64 PC image), coordinator decisions 16:12-16:17:
#   1. "Boot": choice of system with which computer boots (HD Satelit OS, Windows, other systems from UEFI menu) and "Reboot
#      into Windows": a single boot in chosen system (efibootmgr --bootnext), without changing fixed boot order. On old
#      BIOS system choice is made from computer menu, so screen only says this and shows slots.
#   2. Two A/B slots for HD Satelit OS (hds-slot command from hdspc-slot-ab layer): their list and "Return to slot X". Writing
#      the update to the other slot and preparing trials: pregateste_slot.
#   3. "Prepare a stick for the receiver": selected model, image from site (feed/<channel>/imagini.json), downloaded with checksum verification and
#      written to the stick in the format required by the receiver (stick FAT32 with zip archive content); and "Write HD Satelit OS to a stick":
#      .img (or .img.xz) image written block by block to the stick, read back and
# verified. Only removable or USB sticks that DO NOT carry the booted system (root, /boot, /media/hdd) can be written; other disks do not
# appear. The file does not import anything from enigma at load: PC tests are in tests/test_pcx1112b_pornire.py. Commands pass through a
# "run" that can be replaced, so the test does not touch anything.

import hashlib
import json
import lzma
import os
import re
import subprocess
import time
import zipfile


def N_(text):
	return text


TITLU = N_("Pornire")
TITLU_STICK_RECEPTOR = N_("Pregătește un stick pentru receptor")
TITLU_STICK_OS = N_("Scrie HD Satelit OS pe un stick")
MARCAJ_OS = "etc/hdsatelit-os"
HDS_SLOT = "usr/sbin/hds-slot"
NUME_ETICHETA_STICK = "HDSUPDATE"
CANAL_IMPLICIT = "public"
ADRESA_SERVER = "https://stb.hdsatelit.com"
MARIME_BLOC = 4 * 1024 * 1024


def _cale(rad, rel):
	return os.path.join(rad or "/", rel)


def ruleaza_implicit(cmd, timeout=60, intrare=None):
	"""(code, output). Does not throw anything: a missing command gives code 127."""
	try:
		r = subprocess.run(cmd, input=intrare, capture_output=True, text=True, timeout=timeout)
		return r.returncode, (r.stdout or "") + (r.stderr or "")
	except FileNotFoundError:
		return 127, "lipseste %s" % cmd[0]
	except subprocess.TimeoutExpired:
		return 124, "timp depasit"
	except Exception as e:  # noqa
		return 1, type(e).__name__


def este_os(rad=None):
	"""True only on HD Satelit OS image (mark put by hdspc-slot-ab recipe), not on receivers and not in office programs."""
	return os.path.exists(_cale(rad, MARCAJ_OS))


def uefi(rad=None):
	return os.path.isdir(_cale(rad, "sys/firmware/efi"))


# ----------------------------------------------------------------------------------------------------------- system selection (UEFI)
_RE_LINIE = re.compile(r"^Boot([0-9A-Fa-f]{4})(\*?)\s+(.*)$")


def parseaza_efibootmgr(text):
	"""Read output of `efibootmgr -v`: {"current": id, "next": id, "order": [id], "entries": [{id, name, active, path}]}."""
	d = {"acum": "", "urmatoarea": "", "ordine": [], "intrari": []}
	for linie in (text or "").splitlines():
		linie = linie.rstrip()
		if linie.startswith("BootCurrent:"):
			d["acum"] = linie.split(":", 1)[1].strip().upper()
		elif linie.startswith("BootNext:"):
			d["urmatoarea"] = linie.split(":", 1)[1].strip().upper()
		elif linie.startswith("BootOrder:"):
			d["ordine"] = [x.strip().upper() for x in linie.split(":", 1)[1].split(",") if x.strip()]
		else:
			m = _RE_LINIE.match(linie)
			if m:
				rest = m.group(3)
				nume, _sep, cale = rest.partition("\t")
				d["intrari"].append({"id": m.group(1).upper(), "nume": nume.strip(), "activ": bool(m.group(2)), "cale": cale.strip()})
	return d


def fel_intrare(nume, cale=""):
	"""windows, hds (our system: stick bootloader) or other."""
	t = ("%s %s" % (nume, cale)).lower()
	if "windows" in t or "bootmgfw" in t or "bootmgr" in t:
		return "windows"
	if "hd satelit" in t or "linux boot manager" in t or "systemd-boot" in t or "systemd\\systemd-boot" in t:
		return "hds"
	return "altul"


def intrari_pornire(rad=None, ruleaza=ruleaza_implicit):
	"""List of systems to boot: [{id, name, type, current, next}], or {"error": text} when not possible (BIOS, no efibootmgr)."""
	if not uefi(rad):
		return {"eroare": "bios"}
	rc, out = ruleaza(["efibootmgr", "-v"])
	if rc != 0:
		return {"eroare": "efibootmgr", "detalii": out.strip()[:200]}
	p = parseaza_efibootmgr(out)
	lista = []
	for e in p["intrari"]:
		if not e["activ"]:
			continue
		lista.append({"id": e["id"], "nume": e["nume"], "fel": fel_intrare(e["nume"], e["cale"]), "acum": e["id"] == p["acum"],
			"urmatoarea": e["id"] == p["urmatoarea"]})
	return {"intrari": lista, "acum": p["acum"], "urmatoarea": p["urmatoarea"]}


def porneste_in(ident, rad=None, ruleaza=ruleaza_implicit):
	"""A single boot in CHOSEN entry (efibootmgr --bootnext); fixed boot order does not change. (ok, text). Reboot is done by screen."""
	if not re.match(r"^[0-9A-Fa-f]{4}$", ident or ""):
		return False, N_("Sistemul ales nu e valid.")
	info = intrari_pornire(rad, ruleaza)
	if "eroare" in info:
		return False, text_eroare(info)
	if ident.upper() not in [e["id"] for e in info["intrari"]]:
		return False, N_("Sistemul ales nu mai e în lista calculatorului.")
	rc, out = ruleaza(["efibootmgr", "--bootnext", ident.upper()])
	if rc != 0:
		return False, N_("Nu am putut alege sistemul pentru următoarea pornire.")
	return True, N_("Calculatorul pornește data viitoare în sistemul ales.")


def intrare_windows(info):
	for e in info.get("intrari", []):
		if e["fel"] == "windows":
			return e
	return None


def reporneste_in_windows(rad=None, ruleaza=ruleaza_implicit):
	info = intrari_pornire(rad, ruleaza)
	if "eroare" in info:
		return False, text_eroare(info)
	e = intrare_windows(info)
	if not e:
		return False, N_("Nu am găsit Windows în lista de pornire a calculatorului.")
	return porneste_in(e["id"], rad, ruleaza)


def text_eroare(info):
	if info.get("eroare") == "bios":
		return N_("Calculatorul pornește în modul vechi (BIOS): sistemul se alege din meniul calculatorului, la pornire.")
	return N_("Nu pot citi lista sistemelor de pornire a calculatorului.")


# ------------------------------------------------------------------------------------------------------------------------ A/B slots
def sloturi(rad=None, ruleaza=ruleaza_implicit):
	"""[{slot, version, attempts, preferred, current}] from `hds-slot status` and `hds-slot current`; [] when command is missing."""
	exe = _cale(rad, HDS_SLOT)
	if not os.path.exists(exe) and rad is None:
		return []
	rc, out = ruleaza(["sh", exe, "curent"])
	curent = out.strip().split()[-1] if rc == 0 and out.strip() else "a"
	rc, out = ruleaza(["sh", exe, "stare"])
	if rc != 0:
		return []
	lista = []
	for linie in out.splitlines():
		p = linie.split()
		if len(p) < 2 or p[0] not in ("a", "b") or p[1] == "-":
			continue
		d = dict(x.split("=", 1) for x in p[2:] if "=" in x)
		inc = d.get("incercari", "-")
		lista.append({"slot": p[0], "versiune": p[1], "incercari": None if inc == "-" else inc, "preferat": d.get("sort", "") == "hds-1",
			"acum": p[0] == curent})
	return lista


def slot_inactiv(lista, curent=None):
	"""Slot in which update is written: other than the one booted now."""
	acum = curent or next((s["slot"] for s in lista if s["acum"]), "a")
	return "b" if acum == "a" else "a"


def revino_la_celalalt(rad=None, ruleaza=ruleaza_implicit):
	rc, out = ruleaza(["sh", _cale(rad, HDS_SLOT), "revino"])
	if rc != 0:
		return False, N_("Nu am putut schimba slotul.")
	return True, N_("La următoarea pornire calculatorul folosește celălalt slot.")


def pregateste_slot(slot, versiune, radacina_img, nucleu, rad=None, ruleaza=ruleaza_implicit, progres=None):
	"""Write system (ext4 file, .xz accepted) in HDSROOT<S> partition of INACTIVE slot and prepares it for 3 attempts.
	NEVER writes the slot booted now. (ok, text)."""
	if slot not in ("a", "b"):
		return False, N_("Slot necunoscut.")
	lista = sloturi(rad, ruleaza)
	if any(s["slot"] == slot and s["acum"] for s in lista):
		return False, N_("Slotul pornit acum nu se scrie.")
	dev = "/dev/disk/by-label/HDSROOT" + slot.upper()
	if not os.path.exists(_cale(rad, dev.lstrip("/"))):
		return False, N_("Nu găsesc partiția slotului.")
	ok, text = scrie_imagine(radacina_img, _cale(rad, dev.lstrip("/")), progres=progres)
	if not ok:
		return False, text
	rc, out = ruleaza(["sh", _cale(rad, HDS_SLOT), "prove", slot, versiune, nucleu])
	if rc != 0:
		return False, N_("Slotul s-a scris, dar nu l-am putut pregăti pentru pornire.")
	return True, N_("Actualizarea e în celălalt slot; calculatorul o încearcă la următoarea pornire.")


# ------------------------------------------------------------------------------------------------------------------------- stickuri
def parseaza_lsblk(text):
	"""Output of `lsblk -J -b -o NAME,PATH,SIZE,RM,TRAN,TYPE,MODEL,MOUNTPOINTS,HOTPLUG`: disks with what they or their children have
	mounted. Returns [{dev, size, name, usb, mounted:[points], system}]; `sistem` = carries root, /boot or /media/hdd (not written)."""
	try:
		d = json.loads(text)
	except Exception:
		return []
	rez = []
	for x in d.get("blockdevices", []):
		if x.get("type") != "disk":
			continue
		montat = []

		def aduna(n):
			for m in (n.get("mountpoints") or []):
				if m:
					montat.append(m)
			for c in (n.get("children") or []):
				aduna(c)
		aduna(x)
		sistem = any(m in ("/", "/boot", "/media/hdd") or m.startswith("/boot/") for m in montat)

		def da(v):
			return v in (True, 1, "1", "true")
		rez.append({"dev": x.get("path") or "/dev/" + str(x.get("name")), "marime": int(x.get("size") or 0),
			"nume": " ".join(str(x.get("model") or "").split()) or str(x.get("name")), "usb": (x.get("tran") == "usb") or da(x.get("rm")) or da(x.get("hotplug")),
			"montat": montat, "sistem": sistem})
	return rez


def stickuri(rad=None, ruleaza=ruleaza_implicit, minim=0):
	"""Writeable sticks: USB or removable, at least `minimum` bytes, not containing the running system."""
	rc, out = ruleaza(["lsblk", "-J", "-b", "-o", "NAME,PATH,SIZE,RM,TRAN,TYPE,MODEL,MOUNTPOINTS,HOTPLUG"])
	if rc != 0:
		return []
	return [d for d in parseaza_lsblk(out) if d["usb"] and not d["sistem"] and d["marime"] >= minim]


def _cheie_versiune(v):
	return [int(x) if x.isdigit() else 0 for x in re.split(r"[.\-+]", v or "0")]


def modele_receptoare(lista):
	"""From imagini.json (dict): the latest version for each machine; excluding hdspc (PC system is written via a different function)."""
	cele = {}
	for i in lista.get("imagini", []):
		m = i.get("masina")
		if not m or m == "hdspc" or not i.get("adresa") or not i.get("sha256"):
			continue
		if m not in cele or _cheie_versiune(i.get("versiune")) > _cheie_versiune(cele[m].get("versiune")):
			cele[m] = i
	return sorted(cele.values(), key=lambda i: i["masina"])


def imagine_os(lista):
	"""The latest HD Satelit OS image (hdspc machine) from the list, or None."""
	cele = [i for i in lista.get("imagini", []) if i.get("masina") == "hdspc" and i.get("adresa") and i.get("sha256")]
	return max(cele, key=lambda i: _cheie_versiune(i.get("versiune")), default=None)


def citeste_lista(canal=CANAL_IMPLICIT, deschide=None):
	"""List of images on the server. Signature verification is handled by HdsImagineOnline when inside the image; here, list checksums are verified during download."""
	try:
		from Components import HdsImagineOnline as IO
		r = IO.citeste_lista(canal)
		if isinstance(r, tuple):
			r = r[0]
		if isinstance(r, dict) and r.get("imagini") is not None:
			return r
	except Exception:
		pass
	import urllib.request
	url = "%s/feed/%s/imagini.json" % (ADRESA_SERVER, canal)
	with (deschide or urllib.request.urlopen)(url, timeout=30) as f:
		return json.loads(f.read().decode("utf-8"))


def descarca(adresa, dest, sha256, marime=0, deschide=None, progres=None):
	"""Download (with Range resume) to `dest`.partial, verify checksum, then move to `dest`. (ok, text)."""
	import urllib.request
	if not adresa.startswith("http"):
		adresa = ADRESA_SERVER + adresa
	if os.path.exists(dest) and _suma(dest) == sha256:
		return True, ""
	parte = dest + ".partial"
	os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
	avem = os.path.getsize(parte) if os.path.exists(parte) else 0
	cerere = urllib.request.Request(adresa, headers={"Range": "bytes=%d-" % avem} if avem else {})
	try:
		with (deschide or urllib.request.urlopen)(cerere, timeout=60) as r:
			cod = getattr(r, "status", 200)
			if avem and cod != 206:
				avem = 0
			with open(parte, "ab" if avem else "wb") as f:
				while True:
					b = r.read(MARIME_BLOC)
					if not b:
						break
					f.write(b)
					avem += len(b)
					if progres:
						progres(avem, marime)
	except Exception as e:  # noqa
		return False, N_("Descărcarea s-a oprit: %s") % type(e).__name__
	if _suma(parte) != sha256:
		os.remove(parte)
		return False, N_("Fișierul descărcat nu se potrivește cu suma din listă; l-am șters.")
	os.replace(parte, dest)
	return True, ""


def _suma(cale):
	h = hashlib.sha256()
	with open(cale, "rb") as f:
		for b in iter(lambda: f.read(MARIME_BLOC), b""):
			h.update(b)
	return h.hexdigest()


def scrie_stick_receptor(dev, zip_cale, rad=None, ruleaza=ruleaza_implicit, montare=None, stickuri_sigure=None):
	"""FAT32 stick with the receiver's zip archive content (the format required for USB boot: model folder
	at the stick root). `dev` must be one of the safe sticks. (ok, text)"""
	sigure = stickuri_sigure if stickuri_sigure is not None else [d["dev"] for d in stickuri(rad, ruleaza)]
	if dev not in sigure:
		return False, N_("Discul ales nu e un stick care se poate scrie.")
	if not zipfile.is_zipfile(zip_cale):
		return False, N_("Arhiva imaginii nu e valida.")
	montare = montare or "/tmp/hds-stick-receptor"
	rc, o = ruleaza(["sh", "-c", "for p in %s?* ; do umount \"$p\" 2>/dev/null; done; true" % dev])
	rc, o = ruleaza(["wipefs", "-a", dev])
	if rc != 0:
		return False, N_("Nu am putut curăța stickul.")
	rc, o = ruleaza(["sfdisk", "--quiet", dev], intrare="label: dos\n,,c,*\n")
	if rc != 0:
		return False, N_("Nu am putut face partiția pe stick.")
	ruleaza(["partprobe", dev])
	part = dev + ("p1" if re.search(r"\d$", dev) else "1")
	for _i in range(20):
		if os.path.exists(part) or rad is not None:
			break
		time.sleep(0.5)
	rc, o = ruleaza(["mkfs.vfat", "-F", "32", "-n", NUME_ETICHETA_STICK, part], timeout=300)
	if rc != 0:
		return False, N_("Nu am putut formata stickul.")
	os.makedirs(montare, exist_ok=True)
	rc, o = ruleaza(["mount", part, montare])
	if rc != 0:
		return False, N_("Nu am putut deschide stickul.")
	try:
		rc, o = ruleaza(["unzip", "-o", "-q", zip_cale, "-d", montare], timeout=3600)
		ruleaza(["sync"], timeout=600)
	finally:
		ruleaza(["umount", montare], timeout=120)
	if rc != 0:
		return False, N_("Nu am putut pune imaginea pe stick.")
	return True, N_("Stickul e gata. Pune-l în receptor și pornește-l cu stickul introdus.")


def scrie_imagine(sursa, dest, progres=None, verifica=True):
	"""Copy an image file (raw or .xz) to a device/file, block by block, with fsync, and read it back to verify the checksum. (ok, text).
	The device must be selected by the caller from the safe ones."""
	try:
		deschide = lzma.open if sursa.endswith(".xz") else open
		h = hashlib.sha256()
		scris = 0
		with deschide(sursa, "rb") as s, open(dest, "r+b" if os.path.exists(dest) else "wb") as d:
			while True:
				b = s.read(MARIME_BLOC)
				if not b:
					break
				d.write(b)
				h.update(b)
				scris += len(b)
				if progres:
					progres(scris, 0)
			d.flush()
			os.fsync(d.fileno())
		if verifica:
			g = hashlib.sha256()
			with open(dest, "rb") as d:
				ramas = scris
				while ramas > 0:
					b = d.read(min(MARIME_BLOC, ramas))
					if not b:
						break
					g.update(b)
					ramas -= len(b)
			if g.hexdigest() != h.hexdigest():
				return False, N_("Ce am scris nu se potrivește cu imaginea; stickul nu e bun.")
	except Exception as e:  # noqa
		return False, N_("Scrierea s-a oprit: %s") % type(e).__name__
	return True, ""


def scrie_os_pe_stick(dev, img_cale, rad=None, ruleaza=ruleaza_implicit, progres=None, stickuri_sigure=None):
	"""“Write HD Satelit OS to a stick”: hybrid image (UEFI + BIOS) block by block to the stick. (ok, text)"""
	sigure = stickuri_sigure if stickuri_sigure is not None else [d["dev"] for d in stickuri(rad, ruleaza)]
	if dev not in sigure:
		return False, N_("Discul ales nu e un stick care se poate scrie.")
	ruleaza(["sh", "-c", "for p in %s?* ; do umount \"$p\" 2>/dev/null; done; true" % dev])
	ok, text = scrie_imagine(img_cale, dev, progres=progres)
	if not ok:
		return False, text
	ruleaza(["partprobe", dev])
	return True, N_("HD Satelit OS e pe stick. Pornește calculatorul de pe el (meniul de pornire al calculatorului).")


def marime_text(octeti):
	g = octeti / 1073741824.0
	return "%.1f GB" % g if g >= 1 else "%d MB" % (octeti // 1048576)


# ------------------------------------------------------------------------------------------------------------------------ key list Same
# list as TASTE_PC from lib/driver/hdsentrari.h (PC tests compare the two lists): group, key, action. The "Settings > Inputs
# > Keys" screen shows it; keyboard, mouse, and controller control HD Satelit OS like a remote control.
TASTE = [
	('Navigare', 'Sageti', 'Sus / Jos / Stanga / Dreapta'),
	('Navigare', 'Enter sau Spatiu', 'OK'),
	('Navigare', 'Esc sau Backspace', 'Inapoi (EXIT)'),
	('Navigare', 'M sau F12', 'Meniu'),
	('Navigare', 'I sau F5', 'Informatii (INFO)'),
	('Navigare', 'E sau F6', 'Ghidul TV (EPG)'),
	('Canale si volum', 'Pagina sus / jos', 'Canalul urmator / precedent'),
	('Canale si volum', '+ si -', 'Volum'),
	('Canale si volum', 'Cifre 0-9', 'Numarul canalului'),
	('Culori', 'R / G / Y / B sau F1-F4', 'Rosu / Verde / Galben / Albastru'),
	('Functii', 'T', 'Teletext'),
	('Functii', 'A', 'Audio'),
	('Functii', 'S', 'Subtitrare'),
	('Functii', 'P', 'Inregistrari (PVR)'),
	('Functii', 'H', 'Ajutor'),
	('Mouse', 'Clic stanga', 'Alege pe meniuri, liste si butoane'),
	('Mouse', 'Clic dreapta', 'Inapoi (EXIT)'),
	('Mouse', 'Clic pe rotita', 'Meniu'),
	('Mouse', 'Rotita', 'Deruleaza listele; cu Ctrl sau pe imagine: volum'),
	('Controler', 'A', 'OK'),
	('Controler', 'B', 'Inapoi (EXIT)'),
	('Controler', 'X / Y', 'Meniu / Informatii'),
	('Controler', 'Sageti sau stick stang', 'Sus / Jos / Stanga / Dreapta'),
	('Controler', 'Umerii LB / RB', 'Canalul precedent / urmator'),
	('Controler', 'Tragacii LT / RT', 'Volum mai incet / mai tare'),
	('Controler', 'Back / Start / Guide', 'Ghid TV / Pauza / Acasa'),
]


def taste_randuri():
	"""Screen rows with keys: list of texts, with the group before each row."""
	return ["%s: %s  \u2192  %s" % (g, t, f) for g, t, f in TASTE]
