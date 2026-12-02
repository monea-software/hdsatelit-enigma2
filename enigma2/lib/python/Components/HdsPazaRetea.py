# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Video-tool protection status; kernel lookup runs only on the existing network worker."""
import os
import subprocess
import time

SCRIPT = "/etc/init.d/hds-netguard"
_stare = (None, None)


def N_(text):
	return text


TEXT = N_("The protection route for the manufacturer's video tool could not be confirmed.")


def verifica(script=SCRIPT):
	global _stare
	if not os.path.isfile(script):
		_stare = (time.monotonic(), None)
		return None
	try:
		p = subprocess.run([script, "status"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
			stderr=subprocess.DEVNULL, timeout=3, check=False)
		bun = p.returncode == 0 and b"[kernel-route-lookup]" in p.stdout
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
