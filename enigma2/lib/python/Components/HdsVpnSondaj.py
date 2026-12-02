# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Starea VPN pentru teme: un singur lucrator, fara comenzi pe firul interfetei.

Se citesc numai numele interfetelor si existenta procesului, niciodata chei sau
profiluri. Rezultatul necunoscut ori expirat nu afirma ca VPN-ul este pornit.
"""
import subprocess
import threading
import time

INTERVAL = 5.0
VALABIL = 15.0
TERMEN = 2.0
_lacat = threading.Lock()
_ocupat = False
_rezultat = (0.0, False, False)


def _comanda(argv):
	try:
		p = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
			stderr=subprocess.DEVNULL, timeout=TERMEN, check=False)
		return p.returncode, p.stdout[:4096]
	except (OSError, subprocess.TimeoutExpired):
		return -1, b""


def _citeste():
	# Orice interfata WireGuard, inclusiv cele cu nume ales de utilizator.
	cod, text = _comanda(["wg", "show", "interfaces"])
	wg = cod == 0 and bool(text.strip())
	cod, text = _comanda(["pgrep", "-x", "openvpn"])
	return wg, cod == 0 and bool(text.strip())


def _lucreaza():
	global _rezultat, _ocupat
	try:
		wg, ovpn = _citeste()
	except Exception:
		wg, ovpn = False, False
	finally:
		with _lacat:
			_rezultat = (time.monotonic(), wg, ovpn)
			_ocupat = False


def stare(fel="vpn"):
	"""Intoarce imediat ultima stare si cere, la nevoie, o singura recitire."""
	global _ocupat
	acum = time.monotonic()
	with _lacat:
		cand, wg, ovpn = _rezultat
		if not _ocupat and (not cand or acum - cand >= INTERVAL):
			_ocupat = True
			try:
				threading.Thread(target=_lucreaza, name="hds-vpn-stare", daemon=True).start()
			except Exception:
				_ocupat = False
	if not cand or not 0 <= acum - cand < VALABIL:
		return False
	return wg if fel == "wireguard" else ovpn if fel == "openvpn" else wg or ovpn
