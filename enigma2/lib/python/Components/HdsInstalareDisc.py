# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsInstalareDisc.py (PCP1312A, 15.12.2026; Eduard 16:18/16:25): logica ecranului „Instalează pe disc” al lui HD Satelit OS, ca la Windows.
# Tot lucrul pe discuri il face /usr/sbin/hds-instaleaza (reteta hdspc-instalare); aici numai citirea listei (JSON), felul fiecarei
# partitii (Windows, EFI, Recuperare, HD Satelit, date) si textele randurilor. Fara dependinte de enigma2, ca sa se poata proba pe PC.
import json
import os
import subprocess

UNEALTA = "/usr/sbin/hds-instaleaza"
GUID_EFI = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
GUID_RECUPERARE = "de94bba4-06d1-4d40-a16a-bfd50179d6ac"
GUID_MSR = "e3c9e316-0b5c-4db8-817d-f92df00215ae"
GUID_DATE_MS = "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7"
SECTOR = 512
MINIM_INSTALARE = 12 * 1024 ** 3	# HDSROOTA 4 GiB + HDSROOTB 4 GiB + date


def N_(text):
	return text


def ruleaza_implicit(argumente, timeout=1800):
	p = subprocess.run([UNEALTA] + list(argumente), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
	return p.returncode, p.stdout.decode("utf-8", "replace")


def marime(octeti):
	o = float(octeti or 0)
	for u in ("B", "KB", "MB", "GB", "TB"):
		if o < 1024 or u == "TB":
			return ("%.0f %s" % (o, u)) if u in ("B", "KB", "MB") else ("%.1f %s" % (o, u))
		o /= 1024.0


def are_windows(cale, monteaza=None):
	"""NTFS cu Windows\\System32: montat numai pentru citire, intr-un dosar temporar, si demontat imediat."""
	if monteaza is not None:
		return monteaza(cale)
	d = "/tmp/hds-vezi-ntfs"
	try:
		os.makedirs(d, exist_ok=True)
		if subprocess.run(["mount", "-o", "ro", cale, d], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30).returncode != 0:
			return False
		try:
			return os.path.isdir(os.path.join(d, "Windows", "System32"))
		finally:
			subprocess.run(["umount", d], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
	except Exception:
		return False


def fel_partitie(p, monteaza=None):
	"""windows | efi | recuperare | msr | hds | ntfs | <sistemul de fisiere> | gol"""
	tip = (p.get("parttype") or "").lower()
	if tip == GUID_EFI:
		return "efi"
	if tip == GUID_RECUPERARE:
		return "recuperare"
	if tip == GUID_MSR:
		return "msr"
	et = (p.get("label") or p.get("partlabel") or "")
	if et.startswith("HDS"):
		return "hds"
	fs = (p.get("fstype") or "").lower()
	if fs == "ntfs":
		return "windows" if are_windows(p.get("path"), monteaza) else "ntfs"
	return fs or "gol"


def citeste(ruleaza=ruleaza_implicit, monteaza=None):
	cod, text = ruleaza(["discuri"], 120)
	if cod != 0:
		return {"eroare": text.strip()[-300:]}
	try:
		j = json.loads(text[text.index("{"):])
	except Exception as e:
		return {"eroare": "JSON: %s" % e}
	sursa = j.get("sursa") or ""
	liber = j.get("liber") or {}
	discuri = []
	for d in (j.get("lsblk") or {}).get("blockdevices", []):
		if d.get("type") != "disk" or str(d.get("name", "")).startswith(("loop", "ram", "zram", "sr")):
			continue
		parti = []
		for p in d.get("children") or []:
			if p.get("type") != "part":
				continue
			cale = p.get("path") or ""
			nr = "".join(ch for ch in cale[len(d.get("path", "")):] if ch.isdigit())
			parti.append({"cale": cale, "nr": int(nr or 0), "marime": int(p.get("size") or 0), "fs": p.get("fstype") or "",
				"eticheta": p.get("label") or p.get("partlabel") or "", "start": int(p.get("start") or 0),
				"fel": fel_partitie(p, monteaza), "montat": p.get("mountpoint") or ""})
		zone = [{"start": int(z["start"]), "sectoare": int(z["sectoare"]), "marime": int(z["sectoare"]) * SECTOR}
			for z in liber.get(d.get("name"), []) if int(z.get("sectoare", 0)) * SECTOR >= 64 * 1024 ** 2]
		discuri.append({"nume": d.get("name"), "cale": d.get("path"), "marime": int(d.get("size") or 0),
			"model": (d.get("model") or "").strip() or d.get("name"), "tabel": d.get("pttype") or "",
			"amovibil": bool(d.get("rm")), "legatura": d.get("tran") or "", "sursa": d.get("name") == sursa,
			"parti": sorted(parti, key=lambda x: x["start"]), "liber": zone,
			"windows": any(p["fel"] == "windows" for p in parti)})
	return {"uefi": bool(j.get("uefi")), "discuri": discuri}


NUME_FEL = {"windows": N_("Windows"), "efi": N_("pornire EFI"), "recuperare": N_("Recuperare Windows"), "msr": N_("rezervată Microsoft"),
	"hds": N_("HD Satelit OS"), "ntfs": "NTFS", "vfat": "FAT32", "ext4": "ext4", "exfat": "exFAT", "gol": N_("neformatată")}


def text_disc(d, _=lambda t: t):
	t = "%s  %s  (%s%s)" % (d["model"], marime(d["marime"]), (d["tabel"] or _("fără tabel")).upper(), ", USB" if d["legatura"] == "usb" else "")
	if d["sursa"]:
		t += _("  · rulează de pe el (protejat)")
	return t


def text_partitie(p, _=lambda t: t):
	fel = _(NUME_FEL.get(p["fel"], p["fel"] or p["fs"]))
	t = "    %s %d  ·  %s  ·  %s" % (_("Partiția"), p["nr"], marime(p["marime"]), fel)
	if p["eticheta"]:
		t += "  ·  %s" % p["eticheta"]
	return t


def text_liber(z, _=lambda t: t):
	return "    %s  ·  %s" % (_("Spațiu nealocat"), marime(z["marime"]))


def randuri(info, _=lambda t: t):
	"""(text, (fel, disc, element)) pentru lista ecranului, in ordinea de pe disc (partitiile si spatiul liber dupa sectorul de inceput)"""
	r = []
	for d in info.get("discuri", []):
		r.append((text_disc(d, _), ("disc", d, None)))
		elemente = [(p["start"], "parte", p) for p in d["parti"]] + [(z["start"], "liber", z) for z in d["liber"]]
		for _st, fel, e in sorted(elemente, key=lambda x: x[0]):
			r.append((text_partitie(e, _) if fel == "parte" else text_liber(e, _), (fel, d, e)))
	return r


def poate_instala_tot(d):
	return not d["sursa"] and d["marime"] >= MINIM_INSTALARE


def poate_instala_liber(info, d, z):
	return not d["sursa"] and info.get("uefi") and d["tabel"] == "gpt" and z["marime"] >= MINIM_INSTALARE and any(p["fel"] == "efi" for p in d["parti"])


def comanda(argumente, ruleaza=ruleaza_implicit):
	cod, text = ruleaza(argumente)
	return cod == 0, text.strip().splitlines()[-1] if text.strip() else ""
