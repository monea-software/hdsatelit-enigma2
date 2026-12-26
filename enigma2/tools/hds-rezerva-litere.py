#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# hds-rezerva-litere.py (pe PC, cu Pillow): face tabelul de litere al imaginii de rezerva (tools/hds-rezerva-ecran.py)
# din data/fonts/DejaVuSansMono-Bold.ttf, care e deja in imagine (licenta: data/fonts/DejaVuSansMono-Bold.license).
# Pe receptor python3 nu are FreeType si nici Pillow, deci literele vin desenate: o celula de LATIME x INALTIME pixeli
# pe litera, 2 biti pe pixel (4 trepte de acoperire, pentru margini netede), 4 pixeli pe octet, rand dupa rand.
# Setul: ASCII, Latin-1, Latin Extended-A, S si T cu virgula (romana), chirilica de baza (rusa) si semnele tipografice
# folosite in texte (ghilimelele de jos si de sus, linia de pauza scurta, apostroful, punctele de suspensie). Asa se
# pot scrie toate cele 13 limbi ale interfetei.
# Iesirea: blocul dintre semnele "# LITERE-INCEPUT" si "# LITERE-SFARSIT" din tools/hds-rezerva-ecran.py e inlocuit
# (zlib + base64, randuri de 116 semne). Rulare: py -3 tools/hds-rezerva-litere.py [--verifica]
# --verifica: nu scrie nimic, iese cu 1 daca blocul din fisier nu e cel facut acum.
# --desenate <font CJK>: (PNT2212A) the second block, for the screen of an update in Georgian, Arabic and Chinese: the Georgian letters and
# the Arabic forms from the same DejaVu, the Chinese characters of the two texts (po/zh.po) from the font of hdsatelit-fonturi-cjk
# (Noto Sans CJK, OFL), each one in two cells. Run it again when those texts change in po/ar.po or po/zh.po.

import base64
import json
import os
import re
import sys
import unicodedata
import zlib

from PIL import Image, ImageDraw, ImageFont

AICI = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(AICI, "..", "data", "fonts", "DejaVuSansMono-Bold.ttf")
TINTA = os.path.join(AICI, "hds-rezerva-ecran.py")

MARIME = 30
LATIME = 18
INALTIME = 36

INTERVALE = [
	(0x0020, 0x007E),
	(0x00A0, 0x00FF),
	(0x0100, 0x017F),
	(0x0218, 0x021B),
	(0x0370, 0x03FF),
	(0x0400, 0x045F),
	(0x2013, 0x2014),
	(0x2018, 0x201E),
	(0x2026, 0x2026),
]

INCEPUT = "# LITERE-INCEPUT"
SFARSIT = "# LITERE-SFARSIT"


def puncte():
	for a, b in INTERVALE:
		for p in range(a, b + 1):
			yield p


def deseneaza():
	font = ImageFont.truetype(FONT, MARIME)
	urcare, coborare = font.getmetrics()
	sus = (INALTIME - (urcare + coborare)) // 2
	date = bytearray()
	lista = []
	for p in puncte():
		c = chr(p)
		img = Image.new("L", (LATIME, INALTIME), 0)
		d = ImageDraw.Draw(img)
		lat = font.getlength(c)
		x = (LATIME - lat) / 2.0
		d.text((x, sus), c, font=font, fill=255)
		px = img.load()
		for y in range(INALTIME):
			octet = 0
			for xx in range(LATIME):
				v = px[xx, y]
				t = 0 if v < 40 else (1 if v < 110 else (2 if v < 190 else 3))
				octet |= t << (2 * (xx % 4))
				if xx % 4 == 3:
					date.append(octet)
					octet = 0
			if LATIME % 4:
				date.append(octet)
		lista.append(p)
	return lista, bytes(date)


def bloc():
	lista, date = deseneaza()
	b64 = base64.b64encode(zlib.compress(date, 9)).decode("ascii")
	randuri = [b64[i:i + 116] for i in range(0, len(b64), 116)]
	intervale = ", ".join("(0x%04X, 0x%04X)" % ab for ab in INTERVALE)
	text = [INCEPUT + " (facut de tools/hds-rezerva-litere.py din DejaVuSansMono-Bold.ttf; nu se scrie de mana)",
		"LITERE_LATIME = %d" % LATIME,
		"LITERE_INALTIME = %d" % INALTIME,
		"LITERE_INTERVALE = [%s]" % intervale,
		"LITERE_DATE = (",
	]
	text += ['\t"%s"' % r for r in randuri]
	text += [")", SFARSIT]
	return "\n".join(text) + "\n", len(lista), len(date)


# ---------------------------------------------------------------- the update screen in languages the table does not have

TEXTE_ACTUALIZARE = {"actualizare": "Se termină actualizarea software…", "actualizare2": "Nu opri receptorul. Pe un stick USB poate dura câteva "
	"minute; interfața pornește singură la sfârșit."}
DESENATE = ("# DESENATE-INCEPUT", "# DESENATE-SFARSIT")


def din_catalog(limba):
	with open(os.path.join(AICI, "..", "po", limba + ".po"), encoding="utf-8") as f:
		text = f.read()
	u = lambda x: "".join(json.loads(r) for r in x.strip().split("\n"))
	toate = dict((u(a), u(b)) for a, b in re.findall(r'(?m)^msgid ((?:".*"\n)+)msgstr ((?:".*"\n)+)', text))
	return dict((k, toate[v]) for k, v in TEXTE_ACTUALIZARE.items())


def legat_arab(cuvant):
	"""The word with the forms of its letters (isolated, final, initial, medial), written from left to right as it is drawn"""
	parti = re.findall(r"[\x21-\x7e]+|[^\x21-\x7e]+", cuvant)
	if len(parti) > 1:
		return "".join(legat_arab(p) for p in reversed(parti))
	if parti and ord(parti[0][0]) < 0x7F:
		return cuvant		# USB, a full stop
	forme = {}
	for p in range(0xFE70, 0xFEFD):		# one letter, or lam with alef; not the ligatures before them, which the font does not have
		d = unicodedata.decomposition(chr(p)).split()
		if d and d[0] in ("<isolated>", "<final>", "<initial>", "<medial>"):
			forme.setdefault("".join(chr(int(x, 16)) for x in d[1:]), {}).setdefault(d[0][1:-1], chr(p))
	bucati, i = [], 0
	cuvant = "".join(c for c in cuvant if not unicodedata.combining(c))
	while i < len(cuvant):
		n = 2 if cuvant[i:i + 2] in forme and len(cuvant[i:i + 2]) == 2 else 1		# lam with alef
		bucati.append(cuvant[i:i + n])
		i += n
	rez = []
	for i, b in enumerate(bucati):
		f = forme.get(b, {})
		inainte = i > 0 and "initial" in forme.get(bucati[i - 1], {}) and "final" in f
		dupa = i + 1 < len(bucati) and "initial" in f and "final" in forme.get(bucati[i + 1], {})
		rez.append(f.get("medial" if inainte and dupa else "final" if inainte else "initial" if dupa else "isolated", b))
	return "".join(reversed(rez))


def desenat(limba, text, semne):
	"""the text as the screen program draws it; `semne` = the Chinese characters so far, each one two cells from U+E000"""
	if limba == "ar":
		return " ".join(legat_arab(c) for c in text.split())
	rez = ""
	for bucata in re.findall(r"[\x21-\x7e]+|[^\x20-\x7e]", text):
		if ord(bucata[0]) < 0x7F:
			rez += " %s " % bucata
			continue
		if bucata not in semne:
			semne.append(bucata)
		n = 0xE000 + 2 * semne.index(bucata)
		rez += chr(n) + chr(n + 1)
	return " ".join(rez.split())


def celula(font, c, latime, mutat=0):
	urcare, coborare = font.getmetrics()
	img = Image.new("L", (latime, INALTIME), 0)
	ImageDraw.Draw(img).text(((latime - font.getlength(c)) / 2.0, (INALTIME - (urcare + coborare)) // 2 + mutat), c, font=font, fill=255)
	rez = []
	for x0 in range(0, latime, LATIME):
		date = bytearray()
		for y in range(INALTIME):
			octeti = bytearray((LATIME + 3) // 4)
			for x in range(LATIME):
				v = img.getpixel((x0 + x, y))
				octeti[x // 4] |= (0 if v < 40 else (1 if v < 110 else (2 if v < 190 else 3))) << (2 * (x % 4))
			date += octeti
		rez.append(bytes(date))
	return rez


def texte_desenate():
	semne = []
	return dict((limba, dict((k, desenat(limba, v, semne)) for k, v in sorted(din_catalog(limba).items()))) for limba in ("ar", "zh")), semne


def bloc_desenate(font_cjk):
	texte, semne = texte_desenate()
	mono, cjk = ImageFont.truetype(FONT, MARIME), ImageFont.truetype(font_cjk, 32)
	puncte_noi = sorted(set(ord(c) for c in "".join(texte["ar"].values()) if ord(c) > 0x5FF) | set(range(0x10D0, 0x10FB)))
	date = b"".join(celula(mono, chr(p), LATIME)[0] for p in puncte_noi) + b"".join(b"".join(celula(cjk, c, 2 * LATIME)) for c in semne)
	puncte_noi += range(0xE000, 0xE000 + 2 * len(semne))
	b64 = base64.b64encode(zlib.compress(date, 9)).decode("ascii")
	text = [DESENATE[0] + " (made by tools/hds-rezerva-litere.py --desenate; Noto Sans CJK, OFL, for the Chinese characters)",
		"LITERE_IN_PLUS = %s" % json.dumps("".join(chr(p) for p in puncte_noi)), "LITERE_IN_PLUS_DATE = ("]
	text += ['\t"%s"' % b64[i:i + 116] for i in range(0, len(b64), 116)] + [")", "TEXTE_DESENATE = {"]
	for limba in sorted(texte):
		text += ['\t"%s": {' % limba] + ["\t\t%s: %s," % (json.dumps(k), json.dumps(v)) for k, v in sorted(texte[limba].items())] + ["\t},"]
	return "\n".join(text + ["}", DESENATE[1]]) + "\n"


def main():
	if sys.argv[1:2] == ["--desenate"]:
		s = open(TINTA, encoding="utf-8", newline="").read()
		i = s.index(DESENATE[0])
		j = s.index(DESENATE[1], i) + len(DESENATE[1]) + 1
		s = s[:i] + bloc_desenate(sys.argv[2]) + s[j:]
		open(TINTA + ".nou", "w", encoding="utf-8", newline="\n").write(s)
		os.replace(TINTA + ".nou", TINTA)
		return 0
	verifica = "--verifica" in sys.argv[1:]
	nou, n, marime = bloc()
	s = open(TINTA, encoding="utf-8", newline="").read()
	i = s.index(INCEPUT)
	j = s.index(SFARSIT, i) + len(SFARSIT) + 1
	vechi = s[i:j]
	if verifica:
		if vechi != nou:
			print("tabelul de litere din %s nu e cel facut acum" % TINTA)
			return 1
		print("tabelul de litere e la zi (%d litere, %d octeti)" % (n, marime))
		return 0
	s = s[:i] + nou + s[j:]
	open(TINTA + ".nou", "w", encoding="utf-8", newline="\n").write(s)
	os.replace(TINTA + ".nou", TINTA)
	print("scris: %d litere, %d octeti necomprimati" % (n, marime))
	return 0


if __name__ == "__main__":
	sys.exit(main())
