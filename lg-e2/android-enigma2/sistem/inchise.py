# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""What of a finished receiver image must not be in the application: the closed programs of the maker of the board. Nothing is written here by hand: the image carries
the licence of each of its packages (usr/share/hdsatelit/licente/lista.json, made by the build, and the License line of each package) and the files of each package.
  from inchise import Inchise;  i = Inchise(open_tarfile):  i.fisiere (paths to leave out), i.pachete, i.schimbate {path: new content} (the lists, without them)
It stops (exit 1, the names printed) when an installed package has no known licence.
  py -3.12 -I inchise.py ROOTFS.tar ARCHIVE.tar[.gz]      the check of the finished archive against the image it was made from, by another way: only after the License line of
the packages, the paths AND the contents of their files; no kernel module, no firmware, no library asked for and missing."""
import hashlib
import io
import json
import posixpath
import re
import struct
import sys
import tarfile

LISTA, STARE, INFO = "usr/share/hdsatelit/licente/lista.json", "var/lib/opkg/status", "var/lib/opkg/info/"
CLASE = {"copyleft", "copyleft-slab", "permisiva", "fara", "inchisa", "binar"}		# fara = given to everybody, without conditions; binar = firmware given only as a binary
INCHIS = re.compile("CLOSED|Proprietary|Firmware", re.I)


def al_nostru(nume, licenta, reteta=None):
	"""Our own packages without a licence of their own (boot pictures, start scripts) were marked CLOSED until 0.8.2; those we may give away, from 0.8.3 they are GPL-2.0.
	Only a bare CLOSED: a package of ours may also carry the firmware of others (hdsatelit-firmware-bluetooth), and that one is not ours to give."""
	return licenta == "CLOSED" and (bool(reteta and reteta.get("al_nostru")) or nume.startswith("hdsatelit-"))


class Pachete:
	"""the packages of an unpacked image, as opkg knows them"""
	def __init__(self, tar):
		self.tar, self.m = tar, {posixpath.normpath(x.name): x for x in tar.getmembers()}
		self.instalate = re.findall(r"^Package: (\S+)", self.citeste(STARE), re.M)
		self.licente, self.ale = {}, {}		# package -> its License line; file -> its packages
		for p in self.instalate:
			c = INFO + p + ".control"
			self.licente[p] = (re.findall(r"^License:[ \t]*(.*)$", self.citeste(c), re.M) or [""])[0].strip() if c in self.m else ""
			if INFO + p + ".list" in self.m:
				for l in self.citeste(INFO + p + ".list").splitlines():
					self.ale.setdefault(l.split("\t")[0].strip().strip("/"), set()).add(p)

	def citeste(self, n):
		return self.tar.extractfile(self.m[n]).read().decode("utf-8")

	def numai_ale(self, pachete):
		"""the files that belong to these packages and to no other"""
		return {f for f, p in self.ale.items() if p <= pachete and f in self.m and not self.m[f].isdir()}


class Inchise:
	def __init__(self, tar):
		x = Pachete(tar)
		d = json.loads(x.citeste(LISTA))
		nume = {v: k for k, v in d["redenumite"].items()}		# the name in the recipe -> the installed one
		reteta = {q: r for r in d["retete"] for p in r["pachete"] for q in (p, nume.get(p)) if q}
		rele = ["%s: %s" % (p, ce) for p in x.instalate for ce in [
			"no recipe in the list of licences" if p not in reteta else
			"licence of an unknown kind (%s)" % reteta[p]["clasa"] if reteta[p]["clasa"] not in CLASE else
			"no licence in the list" if not [l for l in reteta[p]["licente"] if l.strip()] else
			"no License line in the package" if not x.licente[p] else ""] if ce]
		rele += ["%s: closed, and the list does not say in which package" % c["nume"] for c in d["componente"] if c["clasa"] == "inchisa" and not c.get("pachet")]
		if rele:
			print("STOPPED: packages without a known licence, nothing is made:\n  " + "\n  ".join(rele))
			sys.exit(1)
		# closed if either of the two says so
		self.pachete = {p for p in x.instalate if not al_nostru(p, x.licente[p], reteta[p]) and (reteta[p]["clasa"] in ("inchisa", "binar") or INCHIS.search(x.licente[p]))}
		self.ale_noastre = sorted(p for p in x.instalate if al_nostru(p, x.licente[p], reteta[p]) and INCHIS.search(x.licente[p]))
		self.fisiere = x.numai_ale(self.pachete) | {n for n in x.m if n.startswith(INFO) and n[len(INFO):].rsplit(".", 1)[0] in self.pachete}
		def ramane(r): return any(q in x.licente and q not in self.pachete for p in r["pachete"] for q in (p, nume.get(p)))
		d["retete"] = [r for r in d["retete"] if ramane(r)]
		d["componente"] = [c for c in d["componente"] if not {c.get("pachet"), nume.get(c.get("pachet"))} & self.pachete]
		d["instalate"] = [p for p in d["instalate"] if p not in self.pachete]
		if "rezumat" in d:
			c = {k: 0 for k in d["rezumat"]["pe_clase"]}
			for r in d["retete"]:
				c[r["clasa"]] = c.get(r["clasa"], 0) + 1
			d["rezumat"].update(pachete=len(d["instalate"]), retete=len(d["retete"]), pe_clase=c)
		stare = "\n\n".join(b for b in x.citeste(STARE).strip("\n").split("\n\n") if b.split("\n", 1)[0].partition(":")[2].strip() not in self.pachete) + "\n\n"
		self.schimbate = {LISTA: json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), STARE: stare.encode("utf-8")}


def informatii(vechi, **schimbari):
	"""enigma.info (BoxInfo) with other values; its last line is the md5 of the ones before it"""
	l = [x for x in vechi.decode("utf-8").splitlines() if x and not x.startswith("checksum=")]
	l = [("%s='%s'" % (k, schimbari[k]) if (k := x.split("=", 1)[0]) in schimbari else x) for x in l]
	t = "\n".join(l) + "\n"
	return (t + "checksum=%s\n" % hashlib.md5(t.encode("utf-8")).hexdigest()).encode("utf-8")


def cere(b):
	"""DT_NEEDED of a 32 bit little endian ELF file"""
	if b[:6] != b"\x7fELF\x01\x01":
		return []
	off, = struct.unpack_from("<I", b, 28)
	marime, cate = struct.unpack_from("<HH", b, 42)
	seg = [struct.unpack_from("<8I", b, off + k * marime) for k in range(cate)]
	din = [s for s in seg if s[0] == 2]
	if not din:
		return []
	def unde(v): return next((v - s[2] + s[1] for s in seg if s[0] == 1 and s[2] <= v < s[2] + s[4]), None)
	t = [struct.unpack_from("<iI", b, din[0][1] + k) for k in range(0, din[0][4], 8)]
	siruri = unde(dict(t).get(5, 0))
	return [b[siruri + v:b.index(b"\0", siruri + v)].decode() for k, v in t if k == 1] if siruri is not None else []


def verifica(imagine, arhiva):
	bune = [0, 0]

	def e(ce, rele):
		bune[bool(rele)] += 1
		print("%s %s%s" % ("WRONG" if rele else "   ok", ce, ": " + ", ".join(list(rele)[:12]) if rele else ""))

	with tarfile.open(imagine) as a:
		x = Pachete(a)
		inchise = {p for p in x.instalate if INCHIS.search(x.licente[p]) and not al_nostru(p, x.licente[p])}
		cai = x.numai_ale(inchise)
		# a file that others have too, or an empty one, says nothing
		sume = {hashlib.sha256(a.extractfile(x.m[f]).read()).digest(): f for f in cai if x.m[f].isreg() and x.m[f].size > 64}
		deschise = {hashlib.sha256(a.extractfile(x.m[f]).read()).digest() for f in x.ale if f in x.m and f not in cai and x.m[f].isreg() and x.m[f].size in {x.m[c].size for c in cai}}
		print("%d installed packages, %d closed ones with %d files: %s" % (len(x.instalate), len(inchise), len(cai), ", ".join(sorted(inchise))))
	sume = {k: v for k, v in sume.items() if k not in deschise}
	with tarfile.open(arhiva) as b:
		y = Pachete(b)
		d = json.loads(y.citeste(LISTA))
		fel = {posixpath.basename(n) for n in y.m}
		aceleasi, lipsa, programe = [], {}, 0
		for n, m in y.m.items():
			if m.isreg() and m.size > 64:
				c = b.extractfile(m).read()
				if hashlib.sha256(c).digest() in sume:
					aceleasi.append("%s is %s" % (n, sume[hashlib.sha256(c).digest()]))
				k = cere(c)
				programe += bool(k)
				for l in k:
					if l not in fel:
						lipsa.setdefault(l, []).append(n)
		e("no file at the place of a closed one", sorted(cai & set(y.m)))
		e("no file with the content of a closed one, whatever its name", aceleasi)
		e("no closed package among the installed ones", sorted(inchise & set(y.instalate)))
		e("no closed licence in the packages", sorted(p for p in y.instalate if INCHIS.search(y.licente[p]) and not al_nostru(p, y.licente[p])))
		e("no closed one in the list a person reads", [c["nume"] for c in d["componente"] if c["clasa"] == "inchisa"] + [r["nume"] for r in d["retete"] if r["clasa"] in ("inchisa", "binar") and not al_nostru(r["nume"], " ".join(r["licente"]), r)])
		e("the installed packages are the same in both lists", sorted(set(y.instalate) ^ set(d["instalate"])))
		e("no kernel module", [n for n in y.m if re.search(r"\.ko(\.(xz|gz|zst))?$", n) or n.startswith("lib/modules/")])
		e("no firmware", [n for n in y.m if re.search(r"(^|/)firmware/|\.fw$", n)])
		e("no library asked for and missing (%d programs and libraries read)" % programe, ["%s asked by %s" % (l, ", ".join(q[:3])) for l, q in sorted(lipsa.items())])
		print("ours, marked CLOSED by the build: %s" % ", ".join(p for p in y.instalate if INCHIS.search(y.licente[p]) and al_nostru(p, y.licente[p])))
	print("%d of %d" % (bune[0], sum(bune)))
	return bune[1]


if __name__ == "__main__":
	sys.stdout.reconfigure(encoding="utf-8")
	sys.exit(verifica(sys.argv[1], sys.argv[2]) > 0)
