# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsWidevineGoogle.py: the program (python3, without enigma2) that brings the Widevine module (libwidevinecdm.so,
# ARM on 32-bit) to the receiver from Google servers and places it in the unique image path,
# /home/root/.local/share/widevine/libwidevinecdm.so (+ manifest.json alongside). It only starts Components/HdsWidevine.py, AFTER the
# user has read the Google license on screen and pressed "Accept" (Eduard, 13.11.2026 09:12); without --accept-license it
# does nothing. HD Satelit does not distribute or modify the module: the user's device downloads it directly from Google.
#
# The path (like inputstreamhelper in Kodi): recovery list ChromeOS (recovery.json) -> image of an ARM Chromebook on 32-bit
# (bob, kevin, scarlet; ~1,2 GB, verified with SHA-1 and size) downloaded to --folder (internal memory when space permits,
# with LOC_PESTE_FLASH left free after it, otherwise a stick or disk; HdsWidevine.medium) -> libwidevinecdm.so extracted from the image (Components/HdsChromeOS.py, MIT) -> verified
# as ARM on 32-bit library -> placed in --target -> archive deleted. The module is ~10 MB.
#
# Output, one line at a time, for HdsWidevine.py (and for the user in the
#   log): PERCENT <0-100> | STATUS <text> | DONE <version> | ERROR <code_id>
# <text> Exit codes: 0 done, 2 Google no longer has the image, 4 no accept, 6 not enough
# space, 7 module not in image, 8 not ARM on 32-bit, 9 network/download.

import argparse
import hashlib
import json
import os
import re
import shutil
import ssl
import sys
import time
import urllib.request
import urllib.error

RECOVERY_JSON = "https://dl.google.com/dl/edgedl/chromeos/recovery/recovery.json"
# ARM Chromebooks with 32-bit system (inputstreamhelper config.py, 24.08.2026): removed from updates, last version
# ChromeOS 15509.81.0, module 4.10.2662.3. Direct addresses, if Google removes them from the list.
PLACI = ("bob", "kevin", "scarlet")
ADRESE_DIRECTE = {
	"bob": "https://dl.google.com/dl/edgedl/chromeos/recovery/chromeos_15509.81.0_bob_recovery_stable-channel_mp-v2.bin.zip",
	"kevin": "https://dl.google.com/dl/edgedl/chromeos/recovery/chromeos_15509.81.0_kevin_recovery_stable-channel_mp-v2.bin.zip",
	"scarlet": "https://dl.google.com/dl/edgedl/chromeos/recovery/chromeos_15509.81.0_scarlet_recovery_stable-channel_mp-v8.bin.zip",
}
TINTA = "/home/root/.local/share/widevine"
NUME_CDM = "libwidevinecdm.so"
LOC_PESTE = 20 * 1024 * 1024     # like inputstreamhelper: 20 MB over the archive size (stick, disk)
LOC_PESTE_FLASH = 1024 * 1024 * 1024   # at least 1 GB remains free on the receiver's memory while the archive is there


def rand(text):
	sys.stdout.write(text + "\n")
	sys.stdout.flush()


def versiune(text):
	return tuple(int(x) for x in re.findall(r"\d+", text or "0"))


def alege(intrari, placi=PLACI):
	"""The newest image, then the smallest, among 32-bit ARM boards (like select_best_chromeos_image)."""
	cea_buna = None
	for d in intrari:
		try:
			placa = d["file"].split("_")[2]
		except (KeyError, IndexError, AttributeError):
			continue
		if placa not in placi:
			continue
		d = dict(d, boardname=placa)
		if cea_buna is None or versiune(d.get("version")) > versiune(cea_buna.get("version")) or (
				versiune(d.get("version")) == versiune(cea_buna.get("version")) and
				int(d.get("zipfilesize", 0)) < int(cea_buna.get("zipfilesize", 0))):
			cea_buna = d
	return cea_buna


def _deschide(url, timp=60, metoda=None):
	cerere = urllib.request.Request(url, method=metoda) if metoda else url
	return urllib.request.urlopen(cerere, timeout=timp, context=ssl.create_default_context())


def citeste_lista():
	with _deschide(RECOVERY_JSON) as r:
		return json.loads(r.read().decode("utf-8"))


def elf_arm32(cale):
	"""32-bit ELF library for ARM (EI_CLASS=1, e_machine=40)."""
	with open(cale, "rb") as f:
		h = f.read(20)
	return len(h) == 20 and h[:4] == b"\x7fELF" and h[4] == 1 and h[18:20] == b"\x28\x00"


def versiune_modul(cale):
	"""Version written in the library (4.10.x.y), from its strings; "" if not found."""
	try:
		with open(cale, "rb") as f:
			date = f.read()
	except (IOError, OSError):
		return ""
	m = re.search(rb"(?<![\d.])4\.10\.\d{3,5}\.\d{1,3}(?![\d.])", date)
	return m.group(0).decode("ascii") if m else ""


def pe_flash(dosar, radacina="/"):
	try:
		return os.stat(dosar).st_dev == os.stat(radacina).st_dev
	except OSError:
		return True


def descarca(url, tinta, marime, sha1, pas=4 * 1024 * 1024):
	"""Keeps progress only for the same object; verifies the entire file at the end."""
	partial = tinta + ".partial"
	identitate = {"url": url, "marime": marime, "sha1": sha1}
	meta = partial + ".json"
	try:
		with open(meta, encoding="utf-8") as f:
			aceeasi = json.load(f) == identitate
	except (OSError, ValueError):
		aceeasi = False
	n = os.path.getsize(partial) if aceeasi and os.path.isfile(partial) else 0
	if marime and n > marime:
		n = 0
	if not n:
		with open(partial, "wb"):
			pass
	with open(meta + ".nou", "w", encoding="utf-8") as f:
		json.dump(identitate, f)
	os.replace(meta + ".nou", meta)
	h = hashlib.sha1()
	if n:
		with open(partial, "rb") as f:
			while True:
				b = f.read(pas)
				if not b:
					break
				h.update(b)
	if marime and n == marime:
		if not sha1 or h.hexdigest() == sha1.lower():
			os.replace(partial, tinta)
			os.unlink(meta)
			return
		n, h = 0, hashlib.sha1()
	ultim = -1
	cerere = urllib.request.Request(url, headers={"Range": "bytes=%d-" % n, "Accept-Encoding": "identity"}) if n else url
	inceput = time.monotonic()
	luat = 0
	try:
		raspuns = _deschide(cerere, timp=120)
	except urllib.error.HTTPError as e:
		# The Google list may be missing, so the size is unknown until the first HTTP response.
		# After a stop right at the last byte, Range confirms that the object is already complete.
		complet = e.code == 416 and n and (not marime or n == marime) and (e.headers or {}).get("Content-Range") == "bytes */%d" % n and (not sha1 or h.hexdigest() == sha1.lower())
		e.close()
		if complet:
			os.replace(partial, tinta)
			os.unlink(meta)
			return
		raise
	with raspuns as r:
		cod = getattr(r, "status", 200)
		if n and cod == 200:
			n, h = 0, hashlib.sha1()  # server does not accept Range: restarts the entire object
		elif cod == 206:
			interval = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", r.headers.get("Content-Range", ""))
			if not interval or int(interval[1]) != n or (marime and int(interval[3]) != marime):
				raise IOError("interval HTTP nepotrivit")
			marime = marime or int(interval[3])
		elif cod != 200:
			raise IOError("raspuns HTTP nepotrivit: %s" % cod)
		if not marime:
			lungime = r.headers.get("Content-Length", "")
			if lungime.isdigit():
				marime = int(lungime)
		with open(partial, "ab" if n else "wb") as f:
			_descarca_bucati(r, f, h, n, marime, pas, inceput, luat, ultim)
	n = os.path.getsize(partial)
	if marime and n != marime:
		raise IOError("marimea nu se potriveste: %d in loc de %d" % (n, marime))
	if sha1 and h.hexdigest() != sha1.lower():
		os.unlink(partial)
		raise IOError("suma SHA-1 nu se potriveste")
	os.replace(partial, tinta)
	os.unlink(meta)


def _descarca_bucati(r, f, h, n, marime, pas, inceput, luat, ultim):
	while True:
		bucata = r.read(pas)
		if not bucata:
			break
		f.write(bucata)
		h.update(bucata)
		n += len(bucata)
		luat += len(bucata)
		if marime:
			if n > marime:
				raise IOError("raspunsul depaseste marimea asteptata")
			p = min(90, n * 90 // marime)
			if p != ultim:
				rand("PROCENT %d" % p)
				secunde = max(0, int((marime - n) * (time.monotonic() - inceput) / luat))
				rand("RAMAS %d" % secunde)
				ultim = p


def instaleaza(dosar, tinta, accept):
	if not accept:
		rand("EROARE 4 licenta neacceptata")
		return 4
	try:
		ales = alege(citeste_lista())
	except Exception as e:
		ales = None
		rand("STARE lista Google necitita (%s), incerc adresa directa" % (e,))
	if ales is None:
		ales = {"boardname": "bob", "url": ADRESE_DIRECTE["bob"], "zipfilesize": "0", "sha1": "", "version": "15509.81.0"}
	marime = int(ales.get("zipfilesize") or 0)
	lucru = os.path.join(dosar, "hds-widevine")
	peste = LOC_PESTE_FLASH if pe_flash(dosar) else LOC_PESTE
	partial = os.path.join(lucru, os.path.basename(ales["url"])) + ".partial"
	deja = 0
	try:
		with open(partial + ".json", encoding="utf-8") as f:
			if json.load(f) == {"url": ales["url"], "marime": marime, "sha1": ales.get("sha1", "")}:
				deja = os.path.getsize(partial)
	except (OSError, ValueError):
		pass
	if shutil.disk_usage(dosar).free < max(0, (marime or 1300 * 1024 * 1024) - deja) + peste:
		rand("EROARE 6 loc prea putin")
		return 6
	os.makedirs(lucru, exist_ok=True)
	arhiva = os.path.join(lucru, os.path.basename(ales["url"]))
	pastrat = False
	try:
		rand("STARE descarc imaginea %s de la Google" % ales["boardname"])
		try:
			descarca(ales["url"], arhiva, marime, ales.get("sha1", ""))
		except Exception as e:
			pastrat = True
			rand("EROARE 9 descarcarea: %s" % (e,))
			return 9
		rand("STARE scot modulul din imagine")
		sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
		from HdsChromeOS import ChromeOSImage
		if not ChromeOSImage(arhiva).extract_file(filename=NUME_CDM, extract_path=lucru):
			rand("EROARE 7 modulul nu e in imagine")
			return 7
		scos = os.path.join(lucru, NUME_CDM)
		if not elf_arm32(scos):
			rand("EROARE 8 nu e o biblioteca ARM pe 32 de biti")
			return 8
		rand("PROCENT 95")
		v = versiune_modul(scos)
		os.makedirs(tinta, exist_ok=True)
		nou = os.path.join(tinta, NUME_CDM + ".nou")
		shutil.copyfile(scos, nou)
		os.chmod(nou, 0o644)
		os.replace(nou, os.path.join(tinta, NUME_CDM))
		with open(os.path.join(tinta, "manifest.json.nou"), "w") as f:
			json.dump({"name": "WidevineCdm", "version": v, "x-hds-placa": ales["boardname"],
				"x-hds-chromeos": ales.get("version", ""), "x-hds-sursa": ales["url"]}, f)
		os.replace(os.path.join(tinta, "manifest.json.nou"), os.path.join(tinta, "manifest.json"))
		rand("PROCENT 100")
		rand("GATA %s" % (v or "?"))
		return 0
	finally:
		if not pastrat:
			shutil.rmtree(lucru, ignore_errors=True)


def main(argv=None):
	a = argparse.ArgumentParser(description="Modulul Widevine adus de la Google, dupa acceptul licentei.")
	a.add_argument("--instaleaza", action="store_true")
	a.add_argument("--accept-licenta", action="store_true")
	a.add_argument("--dosar", required=False, default="/media/hdd")
	a.add_argument("--tinta", default=TINTA)
	o = a.parse_args(argv)
	if not o.instaleaza:
		a.print_help()
		return 1
	return instaleaza(o.dosar, o.tinta, o.accept_licenta)


if __name__ == "__main__":
	sys.exit(main())
