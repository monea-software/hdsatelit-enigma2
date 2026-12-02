# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Optional filtering of explicitly labelled adult content in incoming channel lists.
The same policy is used by the editor, M3U import and settings restoration.
No plugin code, network requests or changes to the source archive.
"""
import os
import re
import tarfile
import unicodedata

CHEIE = "config.usage.hds_import_copii"
_FISIER = re.compile(r"(?:bouquets\.(?:tv|radio)|(?:userbouquet|subbouquet)\.[^/\\\x00]+\.(?:tv|radio))\Z")
_EXPLICIT = frozenset(("xxx", "porn", "porno", "pornography", "erotic", "erotica", "erotique", "erotisch", "erotico"))
_CATEGORII = frozenset(("adult", "adults", "adult channels", "adults only", "adulti", "pentru adulti"))
_MARCI = ("playboy", "penthouse", "hustler", "redlight", "dorcel", "brazzers", "private gold", "private spice")


def activ(rad=None):
	if rad is None:
		try:
			from Components.config import config
			return bool(config.usage.hds_import_copii.value)
		except (ImportError, AttributeError):
			return False
	try:
		with open(os.path.join(rad, "etc", "enigma2", "settings"), encoding="utf-8", errors="replace") as f:
			return any(line.strip() == CHEIE + "=true" for line in f)
	except OSError:
		return False


def explicit(nume, categorie=False):
	text = "".join(c for c in unicodedata.normalize("NFKD", nume or "").casefold() if not unicodedata.combining(c))
	words = re.findall(r"[^\W_]+", text, re.UNICODE)
	words = [w for w in words if w not in ("hd", "fhd", "uhd", "4k", "sd", "tv")]
	label = " ".join(words)
	return bool(_EXPLICIT.intersection(words) or any(label == b or label.startswith(b + " ") for b in _MARCI) or
		(categorie and (label in _CATEGORII or (label == "18" and "+" in text))))


def filtreaza(date):
	"""Filter a freshly read Date object; return exact removed identities and changed bouquets.
	Service type is part of identity. Transponders and the user's parental lists are preserved.
	"""
	from Components import HdsEditorCanaleDate as D
	sterse = {k for k, s in date.lamedb.servicii.items() if explicit(s.nume)}
	buchete = set()
	refuri = set()
	vazute = set()

	def aduna(fisier):
		if fisier in vazute or fisier not in date.buchete:
			return
		vazute.add(fisier)
		buchete.add(fisier)
		for i in date.buchete[fisier].intrari:
			if i.fel in ("subbuchet", "alternative"):
				aduna(i.fisier)
			elif i.fel not in ("marcaj", "spatiu"):
				refuri.add(i.ref)
				k = D.k5_din_ref(i.ref)
				if k:
					sterse.add(k)

	for f, b in date.buchete.items():
		if f not in ("bouquets.tv", "bouquets.radio") and explicit(b.nume, True):
			aduna(f)
	# An explicit section continues to the next marker, including channels with neutral names.
	for b in date.buchete.values():
		sectiune = False
		for i in b.intrari:
			if i.fel == "marcaj":
				sectiune = explicit(i.descriere or i.r.nume or D.decodeaza(i.r.cale), True)
			elif sectiune or explicit(i.descriere):
				if i.fel in ("subbuchet", "alternative"):
					aduna(i.fisier)
				refuri.add(i.ref)
				k = D.k5_din_ref(i.ref)
				if k:
					sterse.add(k)
	for k in sterse:
		date.lamedb.scoate(k)
	modificate = set()
	for f, b in list(date.buchete.items()):
		if f in buchete:
			del date.buchete[f]
			continue
		intrari = [i for i in b.intrari if i.fisier not in buchete and i.ref not in refuri and
			D.k5_din_ref(i.ref) not in sterse and not explicit(i.descriere or i.r.nume, i.fel == "marcaj")]
		if len(intrari) != len(b.intrari):
			date.buchete[f] = b.cu(intrari=intrari)
			modificate.add(f)
	return {"servicii": sterse, "buchete": buchete, "modificate": modificate}


def arhiva(cale):
	"""Return replacement bytes for channel files in an already validated settings archive.
	None as a value means omit that bouquet. Only bounded regular channel files are read.
	"""
	from Components import HdsEditorCanaleDate as D
	fisiere = {}
	total = 0
	with tarfile.open(cale, "r:*") as archive:
		for member in archive:
			name = member.name.removeprefix("./")
			if not name.startswith("etc/enigma2/"):
				continue
			name = name[len("etc/enigma2/"):]
			if name not in ("lamedb", "lamedb5") and not _FISIER.fullmatch(name):
				continue
			if not member.isfile() or member.size < 0 or member.size > 16 * 1024 * 1024:
				raise ValueError("channel file size or type")
			total += member.size
			if total > 32 * 1024 * 1024 or name in fisiere:
				raise ValueError("channel archive size or duplicates")
			with archive.extractfile(member) as f:
				fisiere[name] = f.read(member.size)
	d = D.Date()
	for name in ("lamedb", "lamedb5"):
		if name in fisiere:
			d.lamedb.servicii.update(D.citeste_lamedb(fisiere[name]).servicii)
	for name, data in fisiere.items():
		if _FISIER.fullmatch(name):
			d.buchete[name] = D.citeste_buchet(name, data, d.id_nou)
	rez = filtreaza(d)
	out = {name: None for name in rez["buchete"]}
	for name in rez["modificate"]:
		out[name] = d.buchete[name].text().encode("utf-8", "surrogateescape")
	for name in ("lamedb", "lamedb5"):
		if name not in fisiere or not rez["servicii"]:
			continue
		db = D.citeste_lamedb(fisiere[name])
		if db.versiune != 5:
			for k in rez["servicii"]:
				db.scoate(k)
			out[name] = db.text().encode("utf-8", "surrogateescape")
		else:
			rows = []
			for line in fisiere[name].splitlines(keepends=True):
				if line.startswith(b"s:"):
					one = D.citeste_lamedb(b"eDVB services /5/\n" + line)
					if rez["servicii"].intersection(one.servicii):
						continue
				rows.append(line)
			out[name] = b"".join(rows)
	return out
