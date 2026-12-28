# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Our package "Legal Online TV Channels" (the free official channels, checked every two days), from the feed into the application:
  py -3.12 -I lista_canalelor.py WORK        -> WORK/ale-noastre/usr/..., WORK/adaugate.json (its version and sum, for the record of the origin)
The newest one, checked with the sum written in the feed. Its bouquet of all the countries is put second in the list of the person (seminte/bouquets.tv names it)."""
import gzip
import hashlib
import io
import json
import os
import re
import sys
import tarfile
import urllib.request

FEED, PACHET = "https://stb.hdsatelit.com/feed/externe/feed-070/cortexa15hf-neon-vfpv4/", "enigma2-plugin-extensions-legalonlinetv"


def ia(n):
	with urllib.request.urlopen(urllib.request.Request(FEED + n, headers={"User-Agent": "HDSatelit"}), timeout=60) as r:
		return r.read()


lucru = sys.argv[1]
b = [x for x in gzip.decompress(ia("Packages.gz")).decode("utf-8").split("\n\n") if re.search(r"^Package: %s$" % PACHET, x, re.M)][-1]
c = dict(re.findall(r"^(\w+): (.*)$", b, re.M))
ipk = ia(c["Filename"])
if hashlib.sha256(ipk).hexdigest() != c["SHA256sum"]:
	sys.exit("STOPPED: the package is not the one of the feed")
k, date = 8, None
while k < len(ipk) - 60:
	marime = int(ipk[k + 48:k + 58])
	if ipk[k:k + 16].startswith(b"data.tar"):
		date = ipk[k + 60:k + 60 + marime]
	k += 60 + marime + (marime & 1)
n = 0
with tarfile.open(fileobj=io.BytesIO(date)) as t:
	for m in t.getmembers():
		nume = os.path.normpath(m.name).replace("\\", "/")
		if m.isreg() and nume.startswith(("usr/", "etc/enigma2/userbouquet.")):
			p = lucru + "/ale-noastre/" + nume
			os.makedirs(os.path.dirname(p), exist_ok=True)
			with open(p, "wb") as f:
				f.write(t.extractfile(m).read())
			n += 1
# there is no Streamlink in the application: the list without the channels that need it, and without the row that tells to install it
v = lucru + "/ale-noastre/usr/lib/enigma2/python/Plugins/Extensions/LegalOnlineTV/lista-fara-streamlink.tv"
with open(v, encoding="utf-8") as f:
	l = re.sub(r"(?m)^#SERVICE 1:64:FFFF:.*\n(#DESCRIPTION .*\n?)?", "", f.read())
for p in (v, lucru + "/ale-noastre/etc/enigma2/userbouquet.legal_online_tv.tv"):
	with open(p, "w", encoding="utf-8", newline="\n") as f:
		f.write(l)
json.dump({"package": PACHET, "version": c["Version"], "sha256": c["SHA256sum"], "licence": c["License"], "from": FEED + c["Filename"]}, open(lucru + "/adaugate.json", "w", encoding="utf-8"), indent=1)
print("%s %s: %d files" % (PACHET, c["Version"], n))
