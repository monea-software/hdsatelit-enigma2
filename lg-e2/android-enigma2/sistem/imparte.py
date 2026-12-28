# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The archive of the system in four, so that the television opens them at the same time, one on each core (Sistem.sistemul):
  py -3.12 -I imparte.py WORK/sistem.tar.gz WORK [4]        -> WORK/sistem.0.tar.gz ... , WORK/bucati.txt (how many)
The files go in their order each to the one that has the least work so far. At the end all of them are read again and compared with the whole archive."""
import concurrent.futures as cf
import hashlib
import sys
import tarfile


def scrie(intrare, iesire, care):
	with tarfile.open(intrare) as a, tarfile.open(iesire, "w:gz", format=tarfile.GNU_FORMAT, compresslevel=6) as b:
		for k, m in enumerate(a):
			if k in care:
				b.addfile(m, a.extractfile(m) if m.isreg() else None)


def suma(cale):
	r = {}
	with tarfile.open(cale) as a:
		for m in a:
			assert m.name not in r, m.name
			r[m.name] = (m.type, m.mode, int(m.mtime), m.linkname, hashlib.sha256(a.extractfile(m).read()).digest() if m.isreg() else b"")
	return r


if __name__ == "__main__":
	intrare, dosar, cate = sys.argv[1], sys.argv[2], int((sys.argv + ["4"])[3])
	munca, ale = [0] * cate, [set() for _ in range(cate)]
	with tarfile.open(intrare) as a:
		for k, m in enumerate(a):
			i = munca.index(min(munca))
			munca[i] += m.size + 60000		# a file costs about as much as so many bytes: its name, rights and time
			ale[i].add(k)
	iesiri = ["%s/sistem.%d.tar.gz" % (dosar, i) for i in range(cate)]
	with cf.ProcessPoolExecutor(cate) as p:
		list(p.map(scrie, [intrare] * cate, iesiri, ale))
		tot, *bucati = p.map(suma, [intrare] + iesiri)
	assert sum(len(x) for x in bucati) == len(tot) and {k: v for x in bucati for k, v in x.items()} == tot, "the four are not the whole one"
	open(dosar + "/bucati.txt", "w").write("%d\n" % cate)
	print("%d archives, the same %d files as the whole one: %s" % (cate, len(tot), ", ".join("%d files" % len(x) for x in bucati)))
