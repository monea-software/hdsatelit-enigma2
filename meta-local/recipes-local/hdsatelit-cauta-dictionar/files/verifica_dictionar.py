# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# verifica_dictionar.py: paza retetei hdsatelit-cauta-dictionar, la do_install (nu se instaleaza pe receptor). Fiecare
# <limba>.json trebuie sa fie JSON valid, cu "v" = PV-ul retetei, "limba" = numele fisierului, "chei" un obiect cu chei
# stabile (m:, s:, r:, a: urmate de un identificator) si valori "fraza|fraza" deja normalizate (litere mici, fara
# diacritice si fara semne: ce face normalizeaza din Components/HdsCautaSetari.py), sub 4 MB (limita receptorului).
# Folosire: python3 verifica_dictionar.py <dosarul instalat> <PV> <limba> [<limba> ...]
import json
import os
import re
import sys
import unicodedata

CHEIE = re.compile(r"^[msra]:[A-Za-z0-9_./\[\]'\"%-]{1,190}(:[^|]{1,190})?$")
MAX = 4 * 1024 * 1024


def normalizeaza(text):
	t = unicodedata.normalize("NFKD", str(text).casefold())
	t = "".join(c for c in t if not unicodedata.combining(c))
	return " ".join(x for x in re.split(r"[\W_]+", t) if x)


def verifica(d, pv, limbi):
	for lb in limbi:
		cale = os.path.join(d, lb + ".json")
		if os.path.getsize(cale) > MAX:
			return "%s.json are peste 4 MB" % lb
		with open(cale, "rb") as f:
			date = json.loads(f.read().decode("utf-8"))
		if date.get("v") != pv:
			return "%s.json: versiunea %r nu e PV (%s)" % (lb, date.get("v"), pv)
		if date.get("limba") != lb:
			return "%s.json: limba %r" % (lb, date.get("limba"))
		chei = date.get("chei")
		if not isinstance(chei, dict):
			return "%s.json fara chei" % lb
		for k, v in chei.items():
			if not CHEIE.match(k):
				return "%s.json: cheia %r" % (lb, k[:80])
			if not isinstance(v, str) or not v:
				return "%s.json: valoarea cheii %s" % (lb, k)
			for fraza in v.split("|"):
				if not fraza or normalizeaza(fraza) != fraza:
					return "%s.json: fraza nenormalizata la %s: %r" % (lb, k, fraza[:60])
	return None


if __name__ == "__main__":
	if len(sys.argv) < 4:
		sys.exit("folosire: verifica_dictionar.py <dosar> <PV> <limba>...")
	eroare = verifica(sys.argv[1], sys.argv[2], sys.argv[3:])
	if eroare:
		print("hdsatelit-cauta-dictionar: " + eroare)
		sys.exit(1)
	print("hdsatelit-cauta-dictionar: datele sunt bune")
