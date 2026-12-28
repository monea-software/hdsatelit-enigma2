# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""TNR2512A: the wire between the demultiplexer and the decoder (robinet.c) on real recordings of broadcasts: what comes out must be, picture by picture and frame by frame, what
ffmpeg finds in the same file: the same bytes and the same times.
    py -3.12 -B proba-robinet.py OUT_FOLDER FILE.ts:VIDEO_PID:STREAMTYPE:AUDIO_PID:BYPASS ...        (numbers may be 0x..)
STREAMTYPE and BYPASS are the numbers Enigma2 gives to a driver (robinet.c, dec_cerere). Needs gcc in WSL and ffprobe on the PC."""
import hashlib
import json
import os
import subprocess
import sys

AICI = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/")
DVB = AICI + "/../../tuner-retea/pc/dvbfals"


def wsl(cale):
	cale = os.path.abspath(cale).replace("\\", "/")
	return "/mnt/%s%s" % (cale[0].lower(), cale[2:])


def pesuri(cale, sunet):
	"""[(time or None, md5, bytes)] of the packets written by robinet.c"""
	b, r, k, semn = open(cale, "rb").read(), [], 0, b"\0\0\1" + (b"\xc0" if sunet else b"\xe0")
	while k < len(b):
		assert b[k:k + 4] == semn, "no packet at %d" % k
		n, h = b[k + 4] << 8 | b[k + 5], b[k + 8]
		z = k + 6 + n if n else b.find(semn, k + 9 + h)
		z = len(b) if z < 0 else z
		q = b[k + 9:k + 14]
		t = (q[0] >> 1 & 7) << 30 | q[1] << 22 | q[2] >> 1 << 15 | q[3] << 7 | q[4] >> 1 if b[k + 7] & 0x80 else None
		r.append((t, hashlib.md5(b[k + 9 + h:z]).hexdigest(), z - k - 9 - h))
		k = z
	return r


def ffmpeg(ts, pid):
	r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "i:%d" % pid, "-show_packets", "-show_data_hash", "md5", "-show_entries", "packet=pts,size,data_hash", "-of", "json", ts],
		capture_output=True, text=True)
	return [(p.get("pts"), p["data_hash"].split(":")[1], int(p["size"])) for p in json.loads(r.stdout)["packets"]]


def compara(ce, al_nostru, al_lor):
	loc = {}
	for i, x in enumerate(al_lor):
		loc.setdefault(x[1], []).append(i)
	gasite = timpi = gresiti = 0
	ultim = -1
	ordine = True
	for t, h, _n in al_nostru:
		l = loc.get(h)
		if not l:
			continue
		i = l.pop(0)
		gasite += 1
		ordine = ordine and i > ultim
		ultim = i
		lor = al_lor[i][0]
		if t is not None and lor is not None:
			d = abs(t - (lor & 0x1FFFFFFFF))
			timpi += 1
			gresiti += min(d, (1 << 33) - d) > 2		# 2 ticks of 90 kHz = 22 us: rounding
	bun = al_nostru and gasite >= len(al_nostru) - 1 and gasite >= len(al_lor) - 3 and ordine and not gresiti
	print("%s %s: %d ours, %d of ffmpeg, %d the same bytes, %d with a time in both, %d of them different%s" % ("   ok" if bun else "WRONG", ce, len(al_nostru), len(al_lor), gasite, timpi, gresiti, "" if ordine else ", ORDER"))
	if not bun:
		for x, y in list(zip(al_nostru, al_lor))[:6]:
			print("        ", x, y)
	return bool(bun)


iesire = sys.argv[1].replace("\\", "/")
os.makedirs(iesire, exist_ok=True)
prog = iesire + "/proba-robinet"
subprocess.run(["wsl", "-e", "gcc", "-std=gnu11", "-O2", "-g", "-Wall", "-Wextra", "-fsanitize=address,undefined", "-I", wsl(DVB), "-o", wsl(prog), wsl(AICI + "/proba-robinet.c"), wsl(AICI + "/robinet.c"), "-lpthread"], check=True)
bune = rele = 0
for x in sys.argv[2:]:
	ts, vp, vt, ap, at = x.rsplit(":", 4)
	vp, vt, ap, at = (int(v, 0) for v in (vp, vt, ap, at))
	nume = os.path.basename(ts).replace("+", "_")
	print("==", nume)
	r = subprocess.run(["wsl", "-e", wsl(prog), wsl(ts), str(vp), str(vt), str(ap), str(at), wsl(iesire + "/" + nume)], capture_output=True, text=True)
	print("    ", " | ".join(r.stderr.strip().splitlines()[-5:])[:600])
	if r.returncode:
		rele += 1
		print("WRONG the program ended with", r.returncode)
		continue
	for k, pid in ((0, vp), (1, ap)):
		if pid > 0:
			b = compara("sound" if k else "picture", pesuri("%s/%s.%s" % (iesire, nume, "va"[k]), k), ffmpeg(ts, pid))
			bune += b
			rele += not b
print("%d good, %d wrong" % (bune, rele))
sys.exit(bool(rele))
