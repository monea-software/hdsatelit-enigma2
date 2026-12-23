# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Reports sent via QR codes when the receiver cannot reach our server (TODO 1860 b; Eduard 29.10.2026 16:04-16:26):
in the Beta tester menu, a small footer "No internet? Send via QR code", shown ONLY when the tester server is
unreachable; the screen has the general code "Full report (if you don't know what to choose)" and specific codes named
after the user's issue. Each code scanned with a phone opens stb.hdsatelit.com/q/, which automatically submits
the report (server and page published since 29.10.2026).

Code format: CONTRACT-QR.md (work-session/pilot-26-09/boot-error-pic), sections 1-2:
    https://stb.hdsatelit.com/q/#<F><S>.<i>.<n>.<D>
F = type letter, S = CRC-32 (8 lowercase hex) of blob B, i/n = current code index out of total, D = chunk i of
base64url (no "=") of B, B = raw DEFLATE (wbits=-15) of text T in UTF-8. T = "key=value" header until first
empty line, then "== name" sections.

No personal data: text passes through tester log cleaning (HdsBetaTester.curata: no conditional access, passwords,
keys, tokens, Wi-Fi; IP, MAC, emails, web addresses, and movie paths replaced) and
HdsDiagnostic.faraDatePersonale. No channel names, no channel lists, no settings. Receiver fingerprint is only sent
to the registered beta tester (rating >= 2), same as automatic reporting.

Module also loads on PC (tests): system root is provided to every function."""
import base64
import os
import random
import re
import time
import zlib

try:
	from Components import HdsBetaTester as B
except ImportError:  # probes on PC
	import HdsBetaTester as B

PREFIX = "https://stb.hdsatelit.com/q/#"
# general code is always unique; a specific code that is too large becomes a short sequence
CODURI_GENERAL = 1
CODURI_SPECIFIC = 4
# base64 signs on code: with prefix (~44 signs) it fits in QR version 20 (666 bytes, Components/HdsQr)
BUCATA = 600
# report text, before compression (max; truncated from the end of sections)
TEXT_MAX = 16 * 1024
RANDURI_JURNAL = 25


def N_(text):
	return text


FELURI = ("g", "i", "r", "s", "v", "b", "a")
TITLURI = {
	"g": N_("Raport complet (dacă nu știi ce să alegi)"),
	"i": N_("Raport pentru probleme de internet"),
	"r": N_("Raport pentru probleme de recepție"),
	"s": N_("Raport pentru probleme de stocare"),
	"v": N_("Raport pentru probleme de imagine și sunet"),
	"b": N_("Raport pentru probleme la pornire"),
	"a": N_("Raport pentru alte probleme"),
}
RAND_MENIU = N_("Nu ai internet? Trimite prin cod QR")
RAND_MENIU_SCURT = N_("Receptorul nu ajunge la serverul nostru: trimiți raportul cu telefonul.")
INDEMN = N_("Scanează codul cu telefonul: raportul ne ajunge singur.")


def _t(text):
	return B._t(text)


# ------------------------------------------------------------------ readings (only small files, no commands)

def _citeste(radacina, cale, maxim=65536):
	return B._citesteText(B._cale(radacina, cale), maxim) or ""


def _coada(radacina, cale, randuri=RANDURI_JURNAL, octeti=64 * 1024):
	text = B._citesteCoada(B._cale(radacina, cale), octeti) if hasattr(B, "_citesteCoada") else _citeste(radacina,
		cale, octeti)
	return "\n".join([r for r in (text or "").splitlines() if r.strip()][-randuri:])


def _curat(text):
	text = B.curata(text or "")
	try:
		from Components import HdsDiagnostic as D
	except ImportError:
		try:
			import HdsDiagnostic as D
		except ImportError:
			D = None
	if D is not None:
		text = D.faraDatePersonale(text)
	return text


def _stare(radacina):
	mem = B._meminfo(radacina)
	r = ["sus_s=%d" % int(B._sus(radacina) or 0),
		"memorie_kb=%s libera_kb=%s" % (mem.get("MemTotal", "?"), mem.get("MemAvailable", mem.get("MemFree", "?"))),
		"incarcare=%s" % B._incarcare(radacina)]
	try:
		st = os.statvfs(B._cale(radacina, "/"))
		r.append("loc_liber_mib=%d din %d" % (st.f_bavail * st.f_frsize // 1048576, st.f_blocks * st.f_frsize // 1048576))
	except (OSError, AttributeError):
		pass
	return r


def _retea(radacina):
	"""Disks, link, and whether they have an address (excluding the address itself), default route, number of DNS servers."""
	r = []
	for p in B._retea(radacina):
		r.append("%s %s %s %s" % (p.get("fel"), p.get("magistrala"), p.get("nume") or p.get("id"), p.get("driver")))
	baza = B._cale(radacina, "/sys/class/net")
	try:
		placi = sorted(os.listdir(baza))
	except OSError:
		placi = []
	for nume in placi:
		if nume == "lo":
			continue
		stare = _citeste(radacina, "/sys/class/net/%s/operstate" % nume, 64).strip()
		cablu = _citeste(radacina, "/sys/class/net/%s/carrier" % nume, 16).strip()
		viteza = _citeste(radacina, "/sys/class/net/%s/speed" % nume, 16).strip()
		r.append("%s stare=%s legatura=%s viteza=%s" % (B._txt(nume, 16), stare or "?", cablu or "?", viteza or "?"))
	from Components.HdsStareRetea import _local_ipv4
	r.append("adresa_ipv4=%s" % ("da" if _local_ipv4(radacina) else "nu"))
	rute = _citeste(radacina, "/proc/net/route", 16384)
	r.append("ruta_implicita=%s" % ("da" if re.search(r"(?m)^\S+\t00000000\t", rute) else "nu"))
	dns = _citeste(radacina, "/etc/resolv.conf", 8192)
	r.append("servere_dns=%d" % len(re.findall(r"(?m)^\s*nameserver\s", dns)))
	return r


def _tunere(radacina):
	return ["%s %s %s %s" % (t.get("slot", ""), t.get("fel", ""), t.get("nume", ""), "/".join(t.get("moduri") or []))
		for t in B._tunere(radacina)]


def _stocare(radacina):
	r = []
	for rand in _citeste(radacina, "/proc/mounts", 65536).splitlines():
		p = rand.split()
		if len(p) >= 3 and p[0].startswith("/dev/"):
			r.append("%s %s %s" % (p[0], p[1], p[2]))
	for rand in _citeste(radacina, "/proc/partitions", 16384).splitlines()[2:]:
		p = rand.split()
		if len(p) == 4 and re.match(r"(sd[a-z]+\d*|mmcblk\d+(p\d+)?)$", p[3]):
			r.append("partitie %s %s KiB" % (p[3], p[2]))
	return r


def _phiTinut(radacina):
	"""True when /proc/stb/audio/ac3 is readable: /dev/phi (different driver) does not exist or a process keeps it open
	for reading only. On HiSilicon (hi_dvb of SF8008 family) reading ac3 gets the value from an area that exists only
	while the platform daemon (libreader) holds /dev/phi; without it, reading halts the kernel. Same guard
	as writing audio delay in enigma2 (lib/dvb/hdspazaphi.h): link /proc/<pid>/fd/<n> to /dev/phi and, in
	fdinfo/<n>, access mode O_RDONLY."""
	if not os.path.exists(B._cale(radacina, "/dev/phi")):
		return True
	proc = B._cale(radacina, "/proc")
	try:
		pids = [p for p in os.listdir(proc) if p.isdigit()]
	except OSError:
		return False
	for p in pids:
		dosar = os.path.join(proc, p, "fd")
		try:
			fds = os.listdir(dosar)
		except OSError:
			continue
		for n in fds:
			try:
				if os.readlink(os.path.join(dosar, n)) != "/dev/phi":
					continue
				with open(os.path.join(proc, p, "fdinfo", n)) as f:
					for rand in f:
						if rand.startswith("flags:") and int(rand.split()[1], 8) & 3 == os.O_RDONLY:
							return True
			except (OSError, ValueError, IndexError):
				continue
	return False


def _imagine(radacina):
	r = ["hdmi=%s" % B._hdmi(radacina)]
	cai = ["/proc/stb/video/videomode", "/proc/stb/video/aspect", "/proc/stb/vmpeg/0/xres",
		"/proc/stb/vmpeg/0/yres", "/proc/stb/vmpeg/0/framerate", "/proc/stb/audio/hdmi_choices"]
	if _phiTinut(radacina):
		cai.append("/proc/stb/audio/ac3")
	for cale in cai:
		v = _citeste(radacina, cale, 256).strip()
		if v:
			r.append("%s=%s" % (cale.rsplit("/", 2)[-2] + "/" + cale.rsplit("/", 1)[-1], B._txt(v, 80)))
	return r


def _jurnale(radacina, nume):
	"""Image log queue with the given name (from /home/root/logs), cleaned."""
	if "hds-interfata.log" in nume:
		try:
			# FLH2112A: the last rows of the interface log are in RAM until someone reads it
			from Tools.HdsJurnalInterfata import pe_disc
			pe_disc()
		except Exception:
			pass
	r = []
	for n in nume:
		text = _coada(radacina, os.path.join(B.CALE_LOGS, n))
		if text:
			r.append("-- %s" % n)
			r.extend(_curat(text).splitlines())
	return r


def _cadere():
	c = None
	try:
		c = B.ultimulJurnalCadere()
	except Exception:
		c = None
	if not c:
		return []
	randuri = [x for x in (c.get("text") or "").splitlines() if x.strip()][-RANDURI_JURNAL:]
	return ["-- %s" % c.get("nume", "")] + randuri


def _paznic(radacina):
	return _curat(_coada(radacina, B.CALE_PAZNIC, 15)).splitlines()


# sections per type (name, function); general code takes them all in short form
def _sectiuni(fel, radacina):
	if fel == "i":
		return [("retea", _retea(radacina)), ("jurnale", _jurnale(radacina, ("hds-retea.log", "hds-wifi.log")))]
	if fel == "r":
		# no hds-zap.log and scan log: they contain channel names (CONTRACT-QR 2: no channels)
		return [("tunere", _tunere(radacina)), ("jurnale", _jurnale(radacina, ("hds-tuner.log", "hds-motor.log")))]
	if fel == "s":
		return [("stocare", _stocare(radacina)), ("jurnale", _jurnale(radacina, ("hds-discuri.log", "hds-mountall.log",
			"hds-inregistrari.log")))]
	if fel == "v":
		return [("imagine", _imagine(radacina)), ("jurnale", _jurnale(radacina, ("hds-hdmi.log",)))]
	if fel == "b":
		return [("stare", _stare(radacina)), ("paznic", _paznic(radacina)), ("jurnale", _jurnale(radacina,
			("hds-caderi.log", "hds-init-timpi.log"))), ("cadere", _cadere())]
	if fel == "a":
		return [("stare", _stare(radacina)), ("jurnale", _jurnale(radacina, ("hds-actualizare.log",
			"hds-actualizari.log", "hds-extensii.log", "hds-interfata.log"))), ("cadere", _cadere())]
	# g: short from all
	return [("stare", _stare(radacina)), ("retea", _retea(radacina)), ("tunere", _tunere(radacina)),
		("stocare", _stocare(radacina)[:8]), ("paznic", _paznic(radacina)[-5:]), ("cadere", _cadere()[-8:])]


# ------------------------------------------------------------------ text and codes

def cheieNoua():
	return "%012x" % random.getrandbits(48)


def antet(fel, cheie, b=None, radacina="", acum=None, grupe=()):
	"""Report header (CONTRACT-QR 2), as "key=value" lines."""
	model, paza = "", {}
	try:
		model, paza = B.modelSiPaza(radacina or None)
	except Exception:
		pass
	r = ["format=1", "fel=%s" % fel, "masina=%s" % B._txt(model, 40), "model=%s" % B._txt(paza.get("boxtype", "")
		or model, 60), "imagine=%s" % B._txt(B.versiuneImagine(radacina or None), 40),
		"uptime=%d" % int(B._sus(radacina) or 0),
		"ora=%s" % time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(acum if acum is not None else time.time())),
		"limba=%s" % _limba(), "cheie=%s" % cheie, "cod=%s" % cheie[:6].upper()]
	try:
		b = B._b(b)
		if B.inscris(b) or B.notaVeche(b):
			a = B.amprenta(radacina)
			if a:
				r.append("amprenta=%s" % a)
	except Exception:
		pass
	if grupe:
		r.append("grupe=%s" % ",".join(grupe))
	return r


def _limba():
	try:
		from Components.config import config
		return (config.osd.language.value or "en")[:2]
	except Exception:
		return "ro"


def textRaport(fel, cheie=None, b=None, radacina="", acum=None, maxim=TEXT_MAX):
	"""Report text T of type `fel` (CONTRACT-QR 2), truncated to `maxim` bytes."""
	cheie = cheie or cheieNoua()
	grupe = [f for f in FELURI if f != "g"] if fel == "g" else ()
	r = antet(fel, cheie, b, radacina, acum, grupe)
	r.append("")
	for nume, randuri in _sectiuni(fel, radacina):
		if not randuri:
			continue
		r.append("== %s" % nume)
		r.extend(B._txt(x, 300) for x in randuri)
	text = "\n".join(r) + "\n"
	date = text.encode("utf-8")
	if len(date) > maxim:
		text = date[:maxim].decode("utf-8", "ignore").rsplit("\n", 1)[0] + "\n"
	return text


def blob(text):
	c = zlib.compressobj(9, zlib.DEFLATED, -15)
	return c.compress(text.encode("utf-8")) + c.flush()


def adrese(fel, text, bucata=BUCATA, n_max=None):
	"""QR code URLs for text T (CONTRACT-QR 1). With `n_max`: text is shortened from the end until it fits into
	that many codes (general code: only one)."""
	while True:
		b = blob(text)
		d = base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")
		bucati = [d[i:i + bucata] for i in range(0, len(d), bucata)] or [""]
		if n_max is None or len(bucati) <= n_max:
			break
		randuri = text.rstrip("\n").split("\n")
		if len(randuri) <= 12:
			bucati = bucati[:n_max]
			break
		# truncated from the end, one quarter of the excess at a time, until it fits
		taie = max(1, (len(randuri) * (len(bucati) - n_max)) // (len(bucati) * 2))
		text = "\n".join(randuri[:-taie]) + "\n"
	s = "%08x" % (zlib.crc32(b) & 0xFFFFFFFF)
	n = len(bucati)
	return ["%s%s%s.%d.%d.%s" % (PREFIX, fel, s, i + 1, n, x) for i, x in enumerate(bucati)]


def coduri(fel, b=None, radacina="", cheie=None, acum=None):
	"""Type QR code URLs: one for the general code, max CODURI_SPECIFIC for the others."""
	text = textRaport(fel, cheie, b, radacina, acum)
	return adrese(fel, text, n_max=CODURI_GENERAL if fel == "g" else CODURI_SPECIFIC)


def legatura(fel, b=None, radacina="", cheie=None, acum=None):
	"""For web interface (phone opening it usually has internet): ONE link with the full report (n
	= 1, no QR code limit); /q/ page submits it upon opening."""
	return adrese(fel, textRaport(fel, cheie, b, radacina, acum), bucata=10 ** 9)[0]


def titlu(fel):
	return _t(TITLURI[fel])
