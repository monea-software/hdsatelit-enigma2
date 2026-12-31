# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""csctapi/cardlist.h of OSCam Modern without key bytes.

cardlist.h is a table that recognises smart cards by their ATR and sets the EMM filters and the provider name shown in
the web interface. Each entry also has a boxkey and an rsakey field. The code copies them into the reader only for some
entries and only when their rsakey is not "0" (findatr(): if (!strncmp(x.rsakey, "0", 1) == 0) { memcpy(reader->boxkey,
...) ... }). In the upstream source every such rsakey is "0", so the boxkey bytes present in some entries are never used.

This script empties every boxkey that has non-zero bytes (to "\\x00", the same memory content as the entries that have no
boxkey) and sets to "0" every rsakey that is neither "0" nor zero bytes (none in the upstream source). Fields that are
already empty stay as they are. The program behaves exactly as built from the upstream file (card recognition, EMM
filters and names unchanged; the user gives his own boxkey and rsakey in oscam.server, as before), and no key bytes are
part of the program or of the source archive published with it.

The same function is used by the recipe (do_fara_chei) and by the tool that writes the source archive, so the archive
holds exactly the file that was compiled. It stops with an error when the file does not have the expected shape. No
key byte is ever printed.

Usage:
    python3 cardlist_fara_chei.py <csctapi/cardlist.h> [--original <copy>]
        rewrites the file in place; with --original, the file as it was is copied there first (only when something
        is emptied, so a second run keeps the upstream copy)
    python3 cardlist_fara_chei.py --verifica <upstream cardlist.h> <program>
        exit code 1 when a byte string of 4 or more bytes from the string fields of the upstream file is in the program
"""
import re
import shutil
import sys

_SIR = r'"(?:[^"\\]|\\.)*"'
_NR = r"-?[0-9]+"
_SP = r"\s*,\s*"
# name = { "provider", saveemm, blockemm, "atr", atrsize, boxid, "boxkey", "rsakey" }
_INTRARE = re.compile(r"(^[ \t]*[A-Za-z_][A-Za-z0-9_]*\s*=\s*\{\s*" + _SIR + _SP + _NR + _SP + _NR + _SP + _SIR + _SP +
	_NR + _SP + _NR + _SP + r")(" + _SIR + r")(" + _SP + r")(" + _SIR + r")(\s*\})", re.M)
_INCEPUT = re.compile(r"^[ \t]*[A-Za-z_][A-Za-z0-9_]*\s*=\s*\{\s*\"", re.M)
_ZERO = re.compile(r'^"(?:\\x00|\\0)*"\Z')
_HEXA = re.compile(r'"((?:\\x[0-9A-Fa-f]{2})+)"')
BOXKEY_GOL = '"\\x00"'
RSAKEY_GOL = '"0"'


def _boxkey(s):
	return s if _ZERO.match(s) else BOXKEY_GOL


def _rsakey(s):
	return s if (s == RSAKEY_GOL or _ZERO.match(s)) else RSAKEY_GOL


def goleste(text):
	"""(textul fara chei, numarul intrarilor, numarul campurilor golite); ValueError cand fisierul nu are forma asteptata"""
	asteptat = len(_INCEPUT.findall(text))
	if not asteptat:
		raise ValueError("cardlist.h: no table entry found")
	golite = [0]

	def inlocuieste(m):
		bk, rk = _boxkey(m.group(2)), _rsakey(m.group(4))
		golite[0] += (bk != m.group(2)) + (rk != m.group(4))
		return m.group(1) + bk + m.group(3) + rk + m.group(5)
	nou, n = _INTRARE.subn(inlocuieste, text)
	if n != asteptat:
		raise ValueError("cardlist.h: %d entries, %d with the expected fields" % (asteptat, n))
	for m in _INTRARE.finditer(nou):
		if not _ZERO.match(m.group(2)) or not (m.group(4) == RSAKEY_GOL or _ZERO.match(m.group(4))):
			raise ValueError("cardlist.h: an entry still has key bytes")
	# the code must still skip boxkey/rsakey when rsakey is "0" (otherwise "0" would be copied as a key)
	if "memcpy(reader->boxkey" in nou and 'rsakey , "0", 1) == 0' not in nou.replace("rsakey, ", "rsakey , "):
		raise ValueError("cardlist.h: findatr() no longer tests rsakey against \"0\"")
	return nou, n, golite[0]


def siruri_de_octeti(text):
	"""sirurile \\x.. din campurile de text ale fisierului (fara zerourile de la coada), de cel putin 4 octeti"""
	rez = []
	for m in _HEXA.finditer(text):
		b = bytes(int(x, 16) for x in re.findall(r"\\x([0-9A-Fa-f]{2})", m.group(1))).rstrip(b"\0")
		if len(b) >= 4:
			rez.append(b)
	return rez


def main(argv):
	if len(argv) == 3 and argv[0] == "--verifica":
		with open(argv[1], "r", encoding="latin-1", newline="") as f:
			chei = siruri_de_octeti(f.read())
		with open(argv[2], "rb") as f:
			program = f.read()
		gasite = sum(1 for c in chei if c in program)
		print("cardlist.h: %d byte strings checked in the program, %d found" % (len(chei), gasite))
		return 1 if gasite else 0
	if len(argv) not in (1, 3) or (len(argv) == 3 and argv[1] != "--original"):
		print(__doc__)
		return 2
	with open(argv[0], "r", encoding="latin-1", newline="") as f:
		text = f.read()
	nou, n, golite = goleste(text)
	if golite:
		if len(argv) == 3:
			shutil.copyfile(argv[0], argv[2])
		with open(argv[0] + ".nou", "w", encoding="latin-1", newline="") as f:
			f.write(nou)
		shutil.move(argv[0] + ".nou", argv[0])
	print("cardlist.h: %d entries, %d key fields emptied" % (n, golite))
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
