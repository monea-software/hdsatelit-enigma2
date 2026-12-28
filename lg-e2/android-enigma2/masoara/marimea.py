# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""What the package of the application is made of, and how small it could be: by kind, unpacked / as now (gzip) / with xz.

  py -3.12 -I marimea.py WORK/sistem.tar.gz          (one thread, the lowest priority, a few minutes)"""
import collections
import lzma
import re
import sys
import tarfile
import zlib

if sys.platform == "win32":
	import ctypes
	k = ctypes.WinDLL("kernel32")
	k.GetCurrentProcess.restype = ctypes.c_void_p
	k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x40)		# idle

FEL = ((r"usr/share/enigma2/po/", "languages of the menus"), (r"(usr/)?lib/lib(hi_|HA\.|HV\.|chipid)|usr/bin/ofgwrite|lib/modules|lib/firmware", "only for the board (closed parts, flashing, kernel)"),
	(r"usr/share/enigma2/", "skin, pictures, data of enigma2"), (r"usr/lib/enigma2/", "Enigma2 in Python"), (r"usr/lib/gstreamer|usr/lib/libgst", "gstreamer"), (r"usr/lib/python3", "Python itself"),
	(r"usr/bin/enigma2$", "the enigma2 program"), (r"usr/share/fonts", "fonts"), (r"(usr/)?s?bin/|(usr/)?bin/", "programs"), (r"(usr/)?lib/", "libraries"))
g = collections.OrderedDict()
for m in (t := tarfile.open(sys.argv[1])):
	if m.isfile():
		n = m.name.lstrip("./")
		a = g.setdefault(next((f for r, f in FEL if re.match(r, n)), "the rest"), [0, 0, zlib.compressobj(6), 0, lzma.LZMACompressor(preset=6), 0])
		b = t.extractfile(m).read()
		a[0] += 1
		a[1] += len(b)
		a[3] += len(a[2].compress(b))
		a[5] += len(a[4].compress(b))
tot = [0, 0, 0]
for f, a in sorted(g.items(), key=lambda x: -x[1][1]):
	v = (a[1], a[3] + len(a[2].flush()), a[5] + len(a[4].flush()))
	tot = [x + y for x, y in zip(tot, v)]
	print("%6d files %7.1f MB  gzip %6.1f  xz %6.1f  %s" % ((a[0],) + tuple(x / 1e6 for x in v) + (f,)), flush=True)
print("all %.1f MB  gzip %.1f  xz %.1f" % tuple(x / 1e6 for x in tot))
