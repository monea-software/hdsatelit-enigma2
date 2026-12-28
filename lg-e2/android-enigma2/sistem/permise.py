# -*- coding: utf-8 -*-
"""E2A2412A: the system calls an ARM application may use on Android, from bionic's own lists (platform/bionic, libc/SECCOMP_*.TXT and SYSCALLS.TXT of a tag).
  py -3.12 permise.py unistd-eabi.h OUT_FOLDER TAG_FOLDER...
Writes permise-TAG.h for each version (filtru-android.c), interzise.h (radacina.c), and permise-toate.txt: the calls allowed on ALL of them, which repara_libc.py uses, so that one
C library is good for every television (Android 9 does not know the calls with a 64 bit time, for instance: glibc must believe the kernel has none)."""
import os
import re
import sys

antet, iesire, dosare = open(sys.argv[1]).read(), sys.argv[2], sys.argv[3:]
nume = {a: int(b) for a, b in re.findall(r"#define __NR_(\w+)\s+(?:\(__NR_SYSCALL_BASE \+ )?(\d+)\)?", antet)}
nume.update({"__ARM_NR_cacheflush": 0xF0002, "__ARM_NR_set_tls": 0xF0005, "getrlimit": nume["ugetrlimit"], "sync_file_range2": 341})


def randuri(f):
	for l in open(f):
		l = l.split("#")[0].strip()
		m = re.match(r".*?([A-Za-z_0-9]+(?::[A-Za-z_0-9]+)?(?::\d+)?)\s*\(", l)
		if m:
			n = m.group(1).split(":")
			yield n[1] if len(n) > 1 and not n[1].isdigit() else n[0], l[l.rindex(")") + 1:]


def aduna(d, model):
	return {n for f in os.listdir(d) if re.match(model, f) for n, a in randuri(d + "/" + f) if re.search(r"\b(all|arm|lp32)\b", a)}


comune = None
for d in dosare:
	t = os.path.basename(d.rstrip("/"))
	da = aduna(d, r"SYSCALLS|SECCOMP_(WHITE|ALLOW)LIST(_COMMON|_APP)?\.") - aduna(d, r"SECCOMP_(BLACK|BLOCK)LIST(_COMMON|_APP)?\.")
	comune = da if comune is None else comune & da
	open("%s/permise-%s.h" % (iesire, t), "w", newline="\n").write("\n".join("%d, /* %s */" % (nume[x], x) for x in sorted(da, key=lambda x: nume.get(x, 0)) if x in nume))
	print("%-24s %d allowed%s" % (t, len(da), "".join(", ?" + x for x in sorted(da) if x not in nume)))
open(iesire + "/permise-toate.txt", "w", newline="\n").write("\n".join(sorted(comune)))
harta = [0] * 13		# 394 bits: the numbers from 394 up are all forbidden somewhere
for x, n in nume.items():
	if x not in comune and n < 394 and not any(nume.get(y) == n for y in comune):
		harta[n >> 5] |= 1 << (n & 31)
open(iesire + "/interzise.h", "w", newline="\n").write("/* permise.py: the calls forbidden on at least one Android from 8 to 16, one bit each */\nstatic const unsigned INTERZISE[13] = {%s};\n" % ", ".join("0x%08x" % x for x in harta))
print("on all: %d" % len(comune))
