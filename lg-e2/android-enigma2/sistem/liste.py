# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The lists of the installed packages in the form that Extensions gives them before its first installation (Components/HdsPachete.py, pregatire_manifeste): on a new system of
0.8.2 that step alone rewrites 8 of 10 lists, each waiting for the storage. Done here, by the same code of the image, the television has nothing left to write.
  wsl -e python3 liste.py ROOT OUT         ROOT: an unpacked system; the changed lists go to OUT/var/lib/opkg/info; fa_pachet.py puts them in the package
An image from 0.8.3 on does it when it is built: then nothing is changed here."""
import os
import sys

sys.dont_write_bytecode = True
R, O = os.path.realpath(sys.argv[1]), sys.argv[2]
sys.path.append(R + "/usr/lib/enigma2/python")
os.environ.pop("TMPDIR", None)
from Components import HdsPachete as P

conf = P.citeste_configurarea(R)
info = P.cale_manifest(R, conf.info_dir, False)[0]
d = O + conf.info_dir
os.makedirs(d, exist_ok=True)
for n in os.listdir(d):
	os.remove(d + "/" + n)
schimbate = P.pregatire_manifeste(R, conf)
for n, x in schimbate.items():
	with open(d + "/" + n, "wb") as f:
		f.write(bytes.fromhex(x["nou"]))
print("%d lists of packages, %d changed" % (sum(n.endswith(".list") for n in os.listdir(info)), len(schimbate)))
