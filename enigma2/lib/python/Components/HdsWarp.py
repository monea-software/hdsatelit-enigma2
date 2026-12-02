# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Explicit WARP registration/profile generation; tunnel routing remains in HdsVpn."""
import os
import subprocess
import tempfile

PROGRAM = "/usr/bin/wgcf"
TERMS = "https://www.cloudflare.com/application/terms"


def N_(text):
	return text


CONSENT = N_("Create a Cloudflare WARP profile and accept Cloudflare's service terms?\nhttps://www.cloudflare.com/application/terms")


def _vpn():
	from Components import HdsVpn
	return HdsVpn


def _run(args, folder):
	# The utility may print account details; its output is deliberately not written to a journal or returned to UI.
	try:
		with tempfile.TemporaryFile() as output:
			result = subprocess.run(args, cwd=folder, stdin=subprocess.DEVNULL, stdout=output,
				stderr=subprocess.STDOUT, timeout=45, close_fds=True, umask=0o077)
			return result.returncode
	except (OSError, subprocess.SubprocessError):
		return -1


def prepare(agree=False, runner=None):
	V = _vpn()
	if agree is not True:
		return False, V._("Accept Cloudflare's service terms before creating a WARP profile.")
	if not V._executabil(PROGRAM):
		good, message = V.instaleaza("warp")
		if not good:
			return False, message
		if not V._executabil(PROGRAM):
			return False, V._("The WARP profile utility is unavailable.")
	folder = V._cale(V.DOSAR + "/warp")
	account = os.path.join(folder, "account.toml")
	if os.path.islink(folder) or os.path.islink(account):
		return False, V._("The WARP account file is unavailable.")
	V._dosar(V.DOSAR + "/warp")
	run = runner or _run
	base = [V._cale(PROGRAM), "--config", account]
	if not os.path.isfile(account):
		code = run(base + ["register", "--accept-tos"], folder)
		if code != 0 and not os.path.isfile(account):
			return False, V._("Cloudflare registration is unavailable. Try again later or import an existing WARP WireGuard profile.")
	try:
		os.chmod(account, 0o600)
		fd, profile = tempfile.mkstemp(prefix="profile-", suffix=".conf", dir=folder)
		os.close(fd)
		try:
			if run(base + ["generate", "--profile", profile, "--keepalive=25"], folder) != 0:
				return False, V._("The WARP profile could not be generated. Try again later.")
			with open(profile, "rb") as stream:
				data = stream.read(V.MAX_FISIER + 1)
			if len(data) > V.MAX_FISIER:
				return False, V._("The WARP profile is too large.")
			good, message, result = V.adaugaVpn(fisiere=[("Cloudflare-WARP.conf", data)], grup="warp")
			if not good:
				return False, V._("The WARP profile is invalid. The existing VPN settings were kept.")
			return True, V._("WARP profile created. Select Cloudflare WARP and start the VPN when ready.")
		finally:
			if os.path.exists(profile):
				os.unlink(profile)
	except OSError:
		return False, V._("The WARP profile could not be saved.")
