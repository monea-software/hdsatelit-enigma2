# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""AmneziaWG profile fields and userspace interface; routing remains in HdsVpn."""
import os
import re
import time

NUMBERS = ("Jc", "Jmin", "Jmax", "S1", "S2", "S3", "S4")
RANGES = ("H1", "H2", "H3", "H4", "ContentPaddingAddition", "RekeyAfterTime", "RekeyTimeout",
	"RejectAfterTime", "KeepaliveTimeout", "MaxHandshakeAttempts")
STRINGS = ("I1", "I2", "I3", "I4", "I5", "HeaderProtectionKey")
BOOLEANS = ("RandomTrailers", "DisableCookies")
FIELDS = {key.lower():key for key in NUMBERS + RANGES + STRINGS + BOOLEANS}
def _range(value, maximum):
	if value.lower() in ("off", "(off)"):
		return "off"
	if not re.fullmatch(r"[0-9]{1,10}(?:-[0-9]{1,10})?", value):
		return None
	numbers = [int(n) for n in value.split("-")]
	if any(n > maximum for n in numbers) or numbers[0] > numbers[-1]:
		return None
	return "-".join(str(n) for n in numbers)


def analyze(text, name=""):
	from Components import HdsVpn as V
	lines, extras, peer_ranges, errors = [], {}, {}, []
	section, peer = None, -1
	for line in text.lstrip("\ufeff").replace("\r\n", "\n").split("\n"):
		clean = line.split("#", 1)[0].strip()
		if clean.lower() in ("[interface]", "[peer]"):
			section = clean.lower()
			if section == "[peer]":
				peer += 1
		if "=" not in clean:
			lines.append(line)
			continue
		key, value = (part.strip() for part in clean.split("=", 1))
		canonical = FIELDS.get(key.lower())
		if canonical and section == "[interface]":
			valid = None
			if canonical in NUMBERS:
				valid = str(int(value)) if len(value) <= 10 and value.isascii() and value.isdecimal() and int(value) <= 65535 else None
			elif canonical in RANGES:
				valid = _range(value, 0xffffffff)
			elif canonical in BOOLEANS:
				valid = {"on":"on", "off":"off", "true":"on", "false":"off", "1":"on", "0":"off"}.get(value.lower())
			elif canonical == "HeaderProtectionKey":
				valid = value if V._cheieWg(value) else None
			elif 0 < len(value) <= 4096 and all(32 <= ord(c) < 127 for c in value):
				valid = value
			if valid is None or canonical in extras:
				errors.append(V._("Invalid AmneziaWG parameter: %s.") % canonical)
			else:
				extras[canonical] = valid
			continue
		if key.lower() == "persistentkeepalive" and section == "[peer]":
			valid = _range(value, 65535)
			if valid is not None:
				peer_ranges[peer] = valid
				lines.append("PersistentKeepalive = " + ("0" if valid == "off" else valid.split("-")[0]))
				continue
		lines.append(line)
	result = V.analizeazaWg("\n".join(lines), name)
	for index, value in peer_ranges.items():
		if index < len(result["peers"]):
			result["peers"][index]["keepalive"] = value
	if extras.get("Jmin") and extras.get("Jmax") and int(extras["Jmin"]) > int(extras["Jmax"]):
		errors.append(V._("AmneziaWG Jmin must not exceed Jmax."))
	result["greseli"] += errors
	result["ok"] = not result["greseli"]
	result["amneziawg"] = extras
	clean = result["curat"].replace("[Interface]\n", "[Interface]\n" + "".join("%s = %s\n" % item for item in extras.items()), 1)
	# Restore peer-specific keepalive ranges after the strict common WireGuard validation.
	index = -1
	output = []
	for line in clean.splitlines():
		if line == "[Peer]":
			index += 1
			output.append(line)
			if index in peer_ranges:
				output.append("PersistentKeepalive = " + peer_ranges[index])
			continue
		if line.startswith("PersistentKeepalive = ") and index in peer_ranges:
			continue
		output.append(line)
	result["curat"] = "\n".join(output) + "\n"
	return result


def startInterface():
	from Components import HdsVpn as V
	V.incarcaTun()
	try:
		process = V._pornesteProces("amneziawg-go", [V.PROGRAM_AWG_GO, "-f", V.INTERFATA_WG],
			mediu=dict(os.environ, WG_PROCESS_FOREGROUND="1"))
		deadline = time.monotonic() + 5
		while time.monotonic() < deadline:
			if process.poll() is not None:
				break
			path = V._cale("/var/run/amneziawg/" + V.INTERFATA_WG + ".sock")
			if os.path.exists(path) and V.interfataExista(V.INTERFATA_WG):
				return 0, ""
			time.sleep(0.05)
	except OSError:
		pass
	V._opresteProces("amneziawg-go")
	return 1, V._("AmneziaWG could not create its tunnel. See the VPN log.")
