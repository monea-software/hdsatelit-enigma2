# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The memory of an Enigma2 run by proba-enigma2.sh, once a minute, seen from outside. qemu-arm keeps the program in its own process, so the two are told apart: the
program has all its addresses in the 4 GB after GUEST (qemu-arm -B GUEST), everything else is qemu's (its translated code, its tables).
  python3 memorie-qemu.py NAME GUEST SECONDS        NAME = HDS_ECRAN of the run"""
import os
import re
import sys
import time

nume, baza, cat = sys.argv[1], int(sys.argv[2], 0), float(sys.argv[3])


def proces():
	"""the biggest process of this run: Enigma2, not a small program started by it"""
	r = []
	for p in os.listdir("/proc"):
		if p.isdigit():
			try:
				if b"HDS_ECRAN=" + nume.encode() + b"\0" in open("/proc/%s/environ" % p, "rb").read() and os.readlink("/proc/%s/exe" % p).endswith("qemu-arm"):
					r.append((int(open("/proc/%s/statm" % p).read().split()[1]), int(p)))
			except OSError:
				pass
	return max(r)[1] if r else 0


def harti(pid):
	"""{(ours or qemu, start, what): anonymous kB}, and the kB of files"""
	a, fis, k = {}, 0, None
	for l in open("/proc/%d/smaps" % pid):
		m = re.match(r"([0-9a-f]+)-([0-9a-f]+) (\S+) \S+ \S+ \d+\s*(.*)", l)
		if m:
			x = int(m[1], 16)
			k = ("E2" if baza <= x < baza + (1 << 32) else "qemu", x, m[3] + " " + os.path.basename(m[4]))
		elif l.startswith("Rss:"):
			rss = int(l.split()[1])
		elif l.startswith("Anonymous:"):
			v = int(l.split()[1])
			a[k] = v
			fis += rss - v
	return a, fis


t0, inceput = time.time(), None
while not proces() and time.time() - t0 < 120:
	time.sleep(1)
pid, t0, n = proces(), time.time(), 0
while time.time() - t0 < cat:
	try:
		a, fis = harti(pid)
		cpu = sum(int(x) for x in open("/proc/%d/stat" % pid).read().rsplit(")", 1)[1].split()[11:13]) / os.sysconf("SC_CLK_TCK")
	except OSError:
		print("the process has ended", flush=True)
		break
	e2, q = sum(v for k, v in a.items() if k[0] == "E2"), sum(v for k, v in a.items() if k[0] == "qemu")
	if n == 5:
		inceput = a
	s = ""
	if inceput and n % 5 == 0:
		d = sorted(((v - inceput.get(k, 0), k) for k, v in a.items()), reverse=True)[:5]
		s = "; grown since minute 5: " + ", ".join("%s %x %s +%.1f" % (k[0], k[1] - (baza if k[0] == "E2" else 0), k[2], v / 1024) for v, k in d if v > 200)
	print("minute %3d: Enigma2 %.1f MB, qemu %.1f MB, files %.1f MB, processor %.0f s%s" % (n, e2 / 1024, q / 1024, fis / 1024, cpu, s), flush=True)
	n += 1
	time.sleep(max(0, t0 + n * 60 - time.time()))
