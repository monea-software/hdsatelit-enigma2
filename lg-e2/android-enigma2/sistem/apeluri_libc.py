# -*- coding: utf-8 -*-
"""E2A2412A: which functions of our C library ask the kernel for something that Android's filter of applications kills (SIGSYS).
  py -3.12 apeluri_libc.py ALLOWED.txt unistd-eabi.h libc.dis [ld.dis ...]
ALLOWED.txt: the names an ARM application may use (permise.py, from bionic's lists); the .dis files: objdump -d of the unstripped libraries.
The number of the call is the last immediate put in r7 before the svc; sites where it is not an immediate are written with '?'."""
import re
import sys

permise = set(open(sys.argv[1]).read().split())
nume = {int(b): a for a, b in re.findall(r"#define __NR_(\w+)\s+(?:\(__NR_SYSCALL_BASE \+ )?(\d+)\)?", open(sys.argv[2]).read())}
for fis in sys.argv[3:]:
	fn, r7, gasite = "", None, {}
	for l in open(fis, encoding="utf-8", errors="replace"):
		m = re.match(r"[0-9a-f]+ <(.+)>:", l)
		if m:
			fn, r7 = m.group(1), None
			continue
		p = l.rstrip("\n").split("\t")
		if len(p) < 3:
			continue
		op, arg = p[2].strip(), p[3] if len(p) > 3 else ""
		m = re.match(r"r7, #(\d+)", arg)
		if op.startswith("mov") and m:
			r7 = int(m.group(1))
		elif op.startswith(("mov", "ldr")) and arg.startswith("r7,"):
			r7 = None
		if op.startswith("svc"):
			n = nume.get(r7, "?" if r7 is None else str(r7))
			if n not in permise:
				gasite.setdefault(n, []).append((fn, p[0].strip(" :")))
	print("==", fis)
	for n, v in sorted(gasite.items()):
		print("%-22s %s" % (n, "; ".join("%s@%s" % x for x in v[:14])), "... %d" % len(v) if len(v) > 14 else "")
