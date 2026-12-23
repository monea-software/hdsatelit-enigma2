# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Video-tool protection status; kernel lookup runs only on the existing network worker."""
import os
import re
import subprocess
import time

SCRIPT = "/etc/init.d/hds-netguard"
DESTINATIE = "117.78.33.205"
# PZR0512A (TODO 05.12 10:15, AS439/AS462 on Vu+ Ultimo 4K, AS464/AS387 on Novaler): the guarded tool is the closed showiframe of
# Dinobot boards, which has the address written in binary (security-showiframe/CONCLUZIE-SI-MASURI.md, offset 0x2b5dc). On receivers
# with a different showiframe (Vu+, Novaler, Dreambox...) the route has nothing to guard, so the message is pointless.
UNEALTA = "/usr/bin/showiframe"
_stare = (None, None)
_unealta = [None, None]      # [(path, size, mtime_ns), True/False]: reading the binary once, until the file changes


def N_(text):
	return text


TEXT = N_("The protection route for the manufacturer's video tool could not be confirmed.")


def are_unealta(cale=None):
	"""True when showiframe has the guarded address (Dinobot boards), False when the file exists without it, None when the
	file is missing or cannot be read (then the guard remains as before). Only on the network thread (check)."""
	cale = cale or UNEALTA
	try:
		st = os.stat(cale)
	except OSError:
		return None
	semn = (cale, st.st_size, st.st_mtime_ns)
	if _unealta[0] == semn:
		return _unealta[1]
	cautat = DESTINATIE.encode("ascii")
	gasit = False
	coada = b""
	try:
		with open(cale, "rb") as f:
			while True:
				bucata = f.read(1 << 16)
				if not bucata:
					break
				if cautat in coada + bucata:
					gasit = True
					break
				coada = bucata[-(len(cautat) - 1):]
	except OSError:
		return None
	_unealta[:] = [semn, gasit]
	return gasit


def _verifica_vechi(termen):
	ip = next((cale for cale in ("/sbin/ip.iproute2", "/sbin/ip") if os.access(cale, os.X_OK)), None)
	if ip is None:
		return False
	env = dict(os.environ, LC_ALL="C")

	def citeste(argumente, erori):
		ramase = termen - time.monotonic()
		if ramase <= 0:
			raise subprocess.TimeoutExpired(ip, 3)
		return subprocess.run([ip, "-4", "route"] + argumente, stdin=subprocess.DEVNULL,
			stdout=subprocess.PIPE, stderr=erori, timeout=ramase, check=False, env=env)

	ruta = citeste(["show", "exact", DESTINATIE + "/32"], subprocess.DEVNULL)
	if ruta.returncode != 0 or not re.fullmatch(
		br"blackhole 117\.78\.33\.205(?:/32)?(?:[ \t]+[^\r\n]*)?", ruta.stdout.strip()):
		return False
	lookup = citeste(["get", DESTINATIE], subprocess.STDOUT)
	return lookup.returncode == 2 and lookup.stdout.strip() in (
		b"RTNETLINK answers: Invalid argument", b"RTNETLINK answers: Network is unreachable")


def verifica(script=SCRIPT, unealta=None):
	global _stare
	if not os.path.isfile(script) or are_unealta(unealta) is False:
		_stare = (time.monotonic(), None)
		return None
	try:
		termen = time.monotonic() + 3
		p = subprocess.run([script, "status"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
			stderr=subprocess.DEVNULL, timeout=3, check=False)
		raspuns = (p.stdout or b"").strip()
		confirmat = ("blackhole %s: pusa [kernel-route-lookup]" % DESTINATIE).encode("ascii")
		vechi = ("blackhole %s: pusa" % DESTINATIE).encode("ascii")
		bun = p.returncode == 0 and (raspuns == confirmat or
			(raspuns == vechi and _verifica_vechi(termen)))
	except (OSError, subprocess.TimeoutExpired):
		bun = False
	_stare = (time.monotonic(), bun)
	return bun


def mesaj():
	cand, bun = _stare
	if bun is not False or cand is None or not 0 <= time.monotonic() - cand <= 660:
		return ""
	text = TEXT
	try:
		import builtins
		return builtins._(text)
	except AttributeError:
		return text


def pentru_echipa():
	"""The line for the team (op info from support), untranslated, or "" when the guard has nothing to say. The support screen no longer
	shows the human message (PZR0512A, TODO 05.12 08:36 AS462: the human has nothing to do with it), so the team finds out from here."""
	cand, bun = _stare
	if bun is not False or cand is None or not 0 <= time.monotonic() - cand <= 660:
		return ""
	return ("hds-netguard: ruta spre %s neconfirmata la verificarea de acum %d s (/etc/init.d/hds-netguard status; "
		"starea paznicului in /var/run/hds-netguard.stare)" % (DESTINATIE, int(time.monotonic() - cand)))
