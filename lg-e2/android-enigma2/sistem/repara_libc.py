# -*- coding: utf-8 -*-
"""E2A2412A: makes the C library and the loader of the image fit for an Android application: Android's filter kills the whole process (SIGSYS) at a call it
does not allow, where another kernel would answer "not implemented". Works on the finished files, without compiling glibc again (the version for people gets the
same as a small patch of the recipe).
  py -3.12 repara_libc.py ALLOWED.txt unistd-eabi.h UNSTRIPPED.dis FILE OUT [--emulator]
ALLOWED.txt: permise-toate.txt, the calls allowed on every Android from 8 to 16 (permise.py).
UNSTRIPPED.dis: objdump -d of the same library before strip (same build: the code is at the same places; each patched word is checked).
 - accept, send, recv ask for accept4, sendto, recvfrom: same registers, the missing arguments are already zero there;
 - every other forbidden call answers -ENOSYS: glibc has another way for set_robust_list, rseq, clone3, close_range, faccessat2; the calls with a path (chmod, rmdir,
   symlink ...) are asked for in their allowed form by radacina.c."""
import re
import struct
import sys

SCHIMB = {"accept": 366, "send": 290, "recv": 292}
ENOSYS = 0xE3E00025		# mvn r0, #37

permise = set(open(sys.argv[1]).read().split()) | {"arm_sync_file_range"}		# the same number as sync_file_range2
nume = {int(b): a for a, b in re.findall(r"#define __NR_(\w+)\s+(?:\(__NR_SYSCALL_BASE \+ )?(\d+)\)?", open(sys.argv[2]).read())}
cifre = {b: a for a, b in nume.items()}
date = bytearray(open(sys.argv[4], "rb").read())


def cuvant(adr, vechi, nou):
	acum = struct.unpack_from("<I", date, adr)[0]
	if acum != vechi:
		sys.exit("OPRIT: la %#x e %08x, nu %08x: alta constructie" % (adr, acum, vechi))
	struct.pack_into("<I", date, adr, nou)


def cu_numar(instr, n):
	"""the same movw with another number"""
	return (instr & 0xFFF0F000) | ((n >> 12) << 16) | (n & 0xFFF)


fn, r7, corp, facut = "", None, [], {}
literal = {}
linii = open(sys.argv[3], encoding="utf-8", errors="replace").read().split("\n")
for l in linii:
	m = re.match(r"\s*([0-9a-f]+):\t([0-9a-f]{8}) \t\.word", l)
	if m:
		literal[int(m.group(1), 16)] = int(m.group(2), 16)
for l in linii:
	m = re.match(r"[0-9a-f]+ <(.+)>:", l)
	if m:
		fn, r7, corp = m.group(1), None, []
		continue
	m = re.match(r"\s*([0-9a-f]+):\t([0-9a-f]{8}) \t(\S+)\t?(.*)", l)
	if not m:
		continue
	adr, instr, op, arg = int(m.group(1), 16), int(m.group(2), 16), m.group(3), m.group(4)
	k = re.match(r"r([17]), #(\d+)", arg)
	if op == "movw" and k and nume.get(int(k.group(2))) in SCHIMB:
		n = nume[int(k.group(2))]
		cuvant(adr, instr, cu_numar(instr, SCHIMB[n]))
		facut.setdefault(n + " -> %d" % SCHIMB[n], []).append(fn)
		if k.group(1) == "7":
			r7 = SCHIMB[n]
		continue
	if op.startswith("mov") and re.match(r"r7, #\d+", arg):
		r7 = int(re.match(r"r7, #(\d+)", arg).group(1))
	elif op == "ldr" and arg.startswith("r7, [pc"):
		t = re.search(r"@ ([0-9a-f]+)", arg)
		r7 = literal.get(int(t.group(1), 16)) if t else None
	elif arg.startswith("r7,") and op.startswith(("mov", "ldr")):
		r7 = None
	if op == "svc":
		n = nume.get(r7)
		if r7 is None or (n is None and r7 < 0xF0000):
			facut.setdefault("NUMAR NECUNOSCUT, neatins", []).append("%s@%x" % (fn, adr))
		elif r7 < 0xF0000 and n not in permise:
			cuvant(adr, instr, ENOSYS)
			facut.setdefault("fara %s" % n, []).append(fn)

# the calls that can be cancelled go to the kernel through one common function when there are threads, with the number in r1: from 400 up (the calls with a 64 bit
# time and all the newer ones; Android 8, 9 and 10 kill them) it now answers -ENOSYS too. The check stands in the place of msgctl, which is forbidden anyway
adrese = {m.group(2): int(m.group(1), 16) for m in re.finditer(r"^([0-9a-f]+) <(\S+)>:", "\n".join(linii), re.M)}
if "__syscall_cancel_arch" in adrese:
	c, g = adrese["__syscall_cancel_arch"], adrese["__msgctl64"]
	cuvant(c, 0xE1A0C00D, 0xEA000000 | ((g - c - 8) >> 2 & 0xFFFFFF))		# mov ip, sp -> b g
	cod = [0xE3510E19, 0x23E00025, 0x212FFF1E, 0xE1A0C00D]		# cmp r1, #400; mvnhs r0, #37; bxhs lr; mov ip, sp
	cod.append(0xEA000000 | ((c + 4 - (g + 16) - 8) >> 2 & 0xFFFFFF))		# b c + 4
	struct.pack_into("<5I", date, g, *cod)
	facut["cancellable calls from 400 up"] = ["__syscall_cancel_arch, through __msgctl64"]
# only for the emulator of Google (--emulator): its translation of ARM gives now and then a futex call an answer no kernel gives, and the C library ends the program
# then. Each futex call of the library goes through a small check that turns such an answer into -EAGAIN (a wait that ended for nothing, which every caller has to
# expect). The checks lie in the place of fmtmsg and argp_parse, which nobody here uses. Not for people: it would hide a fault of ours
if "--emulator" in sys.argv and "__syscall_cancel_arch" in adrese:
	margini = sorted(set(adrese.values()))
	urm = {x: y for x, y in zip(margini, margini[1:])}
	locuri = [[adrese[n], urm[adrese[n]]] for n in adrese if re.match(r"(fmtmsg|(__)?argp_parse|parse_opt|argp_failure|__argp_failure|hol_help|_help|argp_doc)(@.*)?$", n)]
	n = 0
	fn, r7 = "", None
	for l in linii:
		m = re.match(r"[0-9a-f]+ <(.+)>:", l)
		if m:
			fn, r7 = m.group(1), None
			continue
		m = re.match(r"\s*([0-9a-f]+):\t([0-9a-f]{8}) \t(\S+)\t?(.*)", l)
		if not m:
			continue
		k = re.match(r"r7, #(\d+)", m.group(4))
		if m.group(3).startswith("mov") and k:
			r7 = int(k.group(1))
		if m.group(3) == "svc" and (r7 == 240 or fn == "__syscall_cancel_arch_start"):
			s = int(m.group(1), 16)
			loc = next(x for x in locuri if x[1] - x[0] >= 44)
			c = loc[0]
			loc[0] += 44
			cuvant(s, 0xEF000000, 0xEA000000 | ((c - s - 8) >> 2 & 0xFFFFFF))
			# svc; cmn r0, #4096; bls back; cmn r0, #110; cmnne r0, #11; cmnne r0, #4; cmnne r0, #22; mvnne r0, #10 (only for futex); b back
			inapoi = lambda aici, cond: cond | ((s + 4 - aici - 8) >> 2 & 0xFFFFFF)
			cod = [0xEF000000]
			if fn == "__syscall_cancel_arch_start":
				cod += [0xE35700F0, inapoi(c + 8, 0x1A000000)]		# cmp r7, #240; bne back: the other calls keep their answers
			cod += [0xE3700A01, inapoi(c + 4 * len(cod) + 4, 0x9A000000), 0xE370006E, 0x1370000B, 0x13700004, 0x13700016, 0x13E0000A]
			cod.append(inapoi(c + 4 * len(cod), 0xEA000000))
			struct.pack_into("<%dI" % len(cod), date, c, *cod)
			n += 1
	facut["futex answers checked, for the emulator"] = ["%d places" % n]
open(sys.argv[5], "wb").write(date)
for a, b in sorted(facut.items()):
	print("%-28s %s" % (a, ", ".join(b)))
# the name servers: glibc opens /etc/resolv.conf by itself, past radacina.c, which gives the image's file as fd 77 (a name of the same length)
d = bytes(date)
if d.count(b"/etc/resolv.conf\0") == 1:
	open(sys.argv[5], "wb").write(d.replace(b"/etc/resolv.conf\0", b"/proc/self/fd/77\0"))
	print("/etc/resolv.conf -> /proc/self/fd/77")
