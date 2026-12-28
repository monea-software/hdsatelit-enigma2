# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The root file system of a finished ARM image, from the folder in which its build has put it, and the record of where the application comes from.
  py -3.12 -I din_imagine.py IMAGE_FOLDER WORK [--proba]        --proba: also from a folder that must not be given to people (NU-SE-DA.txt)
IMAGE_FOLDER: SURSA-60.txt (commits of the image and of the layer), SHA256SUMS, the archive with rootfs.tar.bz2, public/info.json when it is published.
Writes WORK/rootfs.tar and WORK/imagine.json, which fa-tot.sh puts in the application (assets/origin.json, usr/share/hdsatelit/application-origin.json): the published
source answers to exactly these commits. Stops when:
 - a sum is not the one written by the build, or the system inside was made from another commit than SURSA-60.txt says;
 - a file that we have changed (WORK/ale-noastre: the C library, the loader, the unpacked programs) is no longer the one it was changed from: README.md, steps 3 and 4."""
import bz2
import glob
import hashlib
import json
import os
import re
import sys
import tarfile
import zipfile

SCHIMBATE = ("lib/libc.so.6", "lib/ld-linux-armhf.so.3", "bin/bash.bash", "usr/bin/wget.wget", "usr/bin/openssl", "usr/sbin/ethtool", "sbin/ip.iproute2")
sys.stdout.reconfigure(encoding="utf-8")


def oprit(t):
	print("STOPPED: " + t)
	sys.exit(1)


def suma(f):
	with open(f, "rb") as g:
		return hashlib.file_digest(g, "sha256").hexdigest()


dosar, lucru = sys.argv[1], sys.argv[2]
if os.path.exists(dosar + "/NU-SE-DA.txt") and "--proba" not in sys.argv:
	oprit(open(dosar + "/NU-SE-DA.txt", encoding="utf-8").read().strip())
sursa = dict(l.strip().split(" ", 1) for l in open(dosar + "/SURSA-60.txt", encoding="utf-8") if " " in l)
sume = {n.lstrip("*"): s for s, n in (l.split(None, 1) for l in open(dosar + "/SHA256SUMS", encoding="utf-8").read().splitlines() if l)}
arhive = [f for f in sume if f.endswith(".zip")]
if len(arhive) != 1:
	oprit("one archive expected in SHA256SUMS, there are %r" % arhive)
print("the archive %s ..." % arhive[0], flush=True)
s = suma(dosar + "/" + arhive[0])
if s != sume[arhive[0]]:
	oprit("%s has the sum %s, the build wrote %s" % (arhive[0], s, sume[arhive[0]]))

d, h, n = bz2.BZ2Decompressor(), hashlib.sha256(), 0
with zipfile.ZipFile(dosar + "/" + arhive[0]) as z, open(lucru + "/rootfs.nou.tar", "wb") as f:
	r = [x for x in z.namelist() if x.endswith("rootfs.tar.bz2")]
	if not r:
		oprit("no rootfs.tar.bz2 in the archive")
	with z.open(r[0]) as g:
		while b := g.read(1 << 20):
			h.update(b)
			while b:
				n += f.write(d.decompress(b))
				b = d.unused_data if d.eof else b""		# packed by several processors: several streams one after another
				if d.eof:
					d = bz2.BZ2Decompressor()
print("rootfs.tar: %.0f MB" % (n / 2 ** 20), flush=True)

ale = lucru + "/ale-noastre.json"		# {file: sum of the original it was made from}
vechi = json.load(open(ale, encoding="utf-8")) if os.path.exists(ale) else {}
with tarfile.open(lucru + "/rootfs.nou.tar") as t:
	m = {os.path.normpath(x.name).replace("\\", "/"): x for x in t.getmembers()}
	def ia(c): return t.extractfile(m[c]).read()
	inauntru = ia("usr/share/hdsatelit/enigma-source").decode().strip()
	if inauntru != sursa["imagine"]:
		oprit("the system was made from the commit %s, SURSA-60.txt says %s" % (inauntru, sursa["imagine"]))
	if ia("usr/bin/enigma2")[:20] [4:5] + ia("usr/bin/enigma2")[18:20] != b"\1\x28\0":
		oprit("not a 32 bit ARM image")
	info = dict(re.findall(r"^(\w+)='(.*)'$", ia("usr/lib/enigma.info").decode(), re.M))
	model = dict(re.findall(r"^(\w+)=(.*)$", ia("etc/hdsatelit-model").decode(), re.M))
	acum = {c: hashlib.sha256(ia(c)).hexdigest() for c in SCHIMBATE if c in m}
altele = [c for c in acum if vechi and vechi.get(c) != acum[c]]
if altele:
	oprit("changed in this image, so what we made from the old ones must be made again (README.md, steps 3 and 4), then delete %s: %s" % (ale, ", ".join(altele)))
os.replace(lucru + "/rootfs.nou.tar", lucru + "/rootfs.tar")
json.dump(acum, open(ale, "w", encoding="utf-8"), indent=1)
o = {"image": {"receiver": model.get("model"), "machine": model.get("machinebuild"), "version": info["imageversion"], "built": sursa.get("facut"), "archive": arhive[0], "archive_sha256": s,
	"rootfs.tar.bz2_sha256": h.hexdigest()},
	"source": {"address": "https://hdsatelit.com/codul-sursa/", "image_commit": sursa["imagine"], "layer_commit": sursa["unelte"]}}
for f in glob.glob(dosar + "/public/info.json"):
	p = json.load(open(f, encoding="utf-8"))
	if h.hexdigest() not in [x["sha256"] for x in p["intrari"]]:
		oprit("the published archive holds another system")
	o["image"].update(published_archive=p["fisier"], published_sha256=p["sha256"])
json.dump(o, open(lucru + "/imagine.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print(json.dumps(o, indent=1, ensure_ascii=False))
