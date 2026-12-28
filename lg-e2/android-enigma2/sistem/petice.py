# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Changes of the image that the version in WORK does not have yet, for trials before the next version (Python files only):
  py -3.12 -I petice.py WORK          sistem/petice/VERSION/*.patch over the files of WORK/rootfs.tar -> WORK/petice/gata; nothing for a version without such a folder
An image that has them needs none. Every patch names the commit of the image it comes from; one that does not fit stops the build."""
import json
import os
import re
import subprocess
import sys
import tarfile

W, AICI = os.path.abspath(sys.argv[1]).replace("\\", "/"), os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
G, IN = W + "/petice/gata", "usr/lib/enigma2/python/"
with open(W + "/imagine.json", encoding="utf-8") as f:
	versiune = json.load(f)["image"]["version"]
D = "%s/petice/%s" % (AICI, versiune)
for d, _s, fis in os.walk(G):		# what is here from another time or another version
	for x in fis:
		os.remove(os.path.join(d, x))
petice = sorted(x for x in os.listdir(D) if x.endswith(".patch")) if os.path.isdir(D) else []
if petice:
	vreau = set()
	for p in petice:
		with open(D + "/" + p, encoding="utf-8") as f:
			vreau |= {IN + x for x in re.findall(r"^\+\+\+ b/lib/python/(\S+)", f.read(), re.M)}
	with tarfile.open(W + "/rootfs.tar") as t:
		for m in t:
			n = m.name.lstrip("./")
			if n in vreau and m.isreg():
				os.makedirs(os.path.dirname(G + "/" + n), exist_ok=True)
				with open(G + "/" + n, "wb") as o:
					o.write(t.extractfile(m).read())
				vreau.discard(n)
	if vreau:
		sys.exit("not in the image: %s" % sorted(vreau))
	for p in petice:
		r = subprocess.run(["patch", "-p3", "--no-backup-if-mismatch", "-F0", "-d", G + "/" + IN, "-i", D + "/" + p], capture_output=True, text=True)
		if r.returncode:
			sys.exit("%s does not fit:\n%s" % (p, r.stdout + r.stderr))
for d, _s, fis in os.walk(G):
	for x in fis:
		if x.endswith(".py"):
			with open(os.path.join(d, x), encoding="utf-8") as f:
				compile(f.read(), x, "exec")
print("changes taken early into %s: %s" % (versiune, ", ".join(x[:-6] for x in petice) or "none"))
