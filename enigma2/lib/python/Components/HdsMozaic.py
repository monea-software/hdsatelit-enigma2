# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMozaic.py: mosaic, i.e., all TV channels of the current channel's transponder on screen at once, on 2, 4 or 9
# cells, with pages (Eduard request from 01.11.2026 12:57 and specification from 14.11.2026 21:06: a key when on a
# channel opens the mosaic with all channels on its transponder; from there you switch to 2, 4 or 9, each with pages).
#
# How cells are viewed (all channels of a transponder come on the same tuner, so the mosaic does not occupy another tuner):
# - chosen cell is LIVE, with sound: decoder 0 (main channel) with video window moved to the cell;
# - second live image, where the board has a second video window (/proc/stb/vmpeg/1, PiP): on 2 it stays on the other cell
#   (both live); on 4 and 9 it cycles through the other cells of the page, PE_CELULA_S at a time, leaving a snapshot behind;
# - other cells show the last snapshot of the channel (snapshots folder from Components/HdsUltimaImagine.py, same key, so
#   snapshots taken here are also used for channel switching, and vice versa), with the channel name and current program;
# - on boards with a single video window, the 0 decoder makes a round through the page channels without picture upon opening,
#   then returns to the chosen cell (any key stops the round).
# Pictures: decoder 0 with grab -v; second window in the composed capture (grab without -v; on HiSilicon "composed DISP
# snapshot" also contains the PiP window, measured on Octagon SF8008 14.11.2026; grab -i 1 there gives the whole decoder 0),
# cropped with PIL on a thread. Without PIL: no picture, the cell remains with the name and show. Decoding on the processor is not
# a way: the image FFmpeg does not have video decoders (recipes-local/ffmpeg).
#
# The top part (up to "effects") imports nothing from enigma: it is tested by tests/test_moz_*.py on PC.

import os

ASEZARI = {2: (2, 1), 4: (2, 2), 9: (3, 3)}   # cells per page -> (columns, rows)
ALEGERI = (2, 4, 9)
IMPLICIT = 9
PE_CELULA_S = 5.0        # how long the second live image stays on a cell before the snapshot (on HiSilicon grab is not
                         # reliable earlier than ~5 s after starting a channel: STADIU-K2C, capture pause PAUZA_ZAP_S)
RUNDA_UNU_S = 5.0        # on boards with one decoder: how long decoder 0 stays on a channel in the round at opening
LATIME_COMPUS = 960      # width of the composed capture from which the cell is cropped
CALITATE = 70
MIN_OCTETI = 2500        # like HdsUltimaImagine: a smaller snapshot is a black screen or unencrypted channel
TIPURI_TV = ("1", "11", "16", "19", "1F", "20", "86", "C3")   # types from service_types_tv, hex as in reference
SERVICE_TYPES_TV = ("(type == 1) || (type == 17) || (type == 22) || (type == 25) || (type == 31) || (type == 32) || "
	"(type == 134) || (type == 195)")

# geometry at 1920x1080 (scales according to the interface screen)
BAZA_L, BAZA_H = 1920, 1080
SUS = 84          # title and page
JOS = 64          # button bar
MARGINE = 48
SPATIU = 18
ETICHETA = 64     # below image: number and name, then program
CHENAR = 4


def asezareEfectiva(aleasa, n):
	"""-> 2, 4 or 9: chosen layout, but the smallest one that fits all channels when there are fewer (3
	channels with 9 chosen -> 4); n = number of channels."""
	try:
		aleasa = int(aleasa)
	except (TypeError, ValueError):
		aleasa = IMPLICIT
	if aleasa not in ALEGERI:
		aleasa = IMPLICIT
	nevoie = max(1, min(int(n or 0), aleasa))
	for a in ALEGERI:
		if a >= nevoie:
			return a
	return ALEGERI[-1]


def coloaneRanduri(pe_pagina):
	return ASEZARI.get(pe_pagina, ASEZARI[IMPLICIT])


def pagini(n, pe_pagina):
	return max(1, (int(n or 0) + pe_pagina - 1) // pe_pagina)


def paginaIndexului(i, pe_pagina):
	return max(0, int(i)) // pe_pagina


def celulelePaginii(pagina, pe_pagina, n):
	"""channel indices on the page (at most pe_pagina)"""
	inceput = pagina * pe_pagina
	return list(range(inceput, min(n, inceput + pe_pagina)))


def muta(i, directie, n, pe_pagina):
	"""New chosen cell after an arrow. left/right: previous/next channel, and across pages (from last to
	first); up/down: row above/below, with transition to the neighboring page."""
	if n <= 0:
		return 0
	coloane = coloaneRanduri(pe_pagina)[0]
	i = min(max(0, int(i)), n - 1)
	if directie == "dreapta":
		return (i + 1) % n
	if directie == "stanga":
		return (i - 1) % n
	randuri = coloaneRanduri(pe_pagina)[1]
	if randuri == 1 and directie in ("sus", "jos"):
		# on 1x2 there are no rows: up/down = neighboring page
		return paginaVecina(i, 1 if directie == "jos" else -1, n, pe_pagina)
	if directie == "jos":
		j = i + coloane
		if j < n:
			return j
		# below the last row: last cell if it's on another page or on the same row further to the left, otherwise up to the first page
		if paginaIndexului(n - 1, pe_pagina) != paginaIndexului(i, pe_pagina) or (n - 1) // coloane > i // coloane:
			return n - 1
		return i % coloane
	if directie == "sus":
		j = i - coloane
		return j if j >= 0 else n - 1
	return i


def paginaVecina(i, pas, n, pe_pagina):
	"""P+ (step 1) / P- (step -1): same position on next/previous page (circular); on a shorter page, the last cell"""
	if n <= 0:
		return 0
	total = pagini(n, pe_pagina)
	p = (paginaIndexului(i, pe_pagina) + pas) % total
	return min(p * pe_pagina + (i % pe_pagina), n - 1)


def urmatoareaDeVizitat(celule, vii, ultima):
	"""Cell (channel index) on which the second live image runs after `ultima`: in order, through the page cells that are
	not already live; None when there is none."""
	ramase = [c for c in celule if c not in vii]
	if not ramase:
		return None
	if ultima is None:
		return ramase[0]
	for c in ramase:
		if c > ultima:
			return c
	return ramase[0]


def _scala(v, f):
	return int(round(v * f))


def geometrie(latime, inaltime, pe_pagina):
	"""-> list of pe_pagina cells, each a dict with "video" (x, y, w, h; 16:9, centered), "label" (below image)
	and "border" (image and label, with selection margin), in interface screen pixels."""
	coloane, randuri = coloaneRanduri(pe_pagina)
	f = float(latime) / BAZA_L
	fy = float(inaltime) / BAZA_H
	sus, jos, margine, spatiu = _scala(SUS, fy), _scala(JOS, fy), _scala(MARGINE, f), _scala(SPATIU, f)
	eticheta, chenar = _scala(ETICHETA, fy), max(2, _scala(CHENAR, f))
	zona_l = latime - 2 * margine
	zona_h = inaltime - sus - jos
	cel_l = (zona_l - (coloane - 1) * spatiu) // coloane
	cel_h = (zona_h - (randuri - 1) * spatiu) // randuri
	vid_l = min(cel_l - 2 * chenar, int((cel_h - eticheta - 2 * chenar) * 16 / 9))
	vid_l -= vid_l % 2
	vid_h = int(vid_l * 9 / 16)
	vid_h -= vid_h % 2
	# grid centered on screen
	tot_l = coloane * cel_l + (coloane - 1) * spatiu
	tot_h = randuri * cel_h + (randuri - 1) * spatiu
	x0 = (latime - tot_l) // 2
	y0 = sus + (zona_h - tot_h) // 2
	rez = []
	for k in range(pe_pagina):
		c, r = k % coloane, k // coloane
		cx = x0 + c * (cel_l + spatiu)
		cy = y0 + r * (cel_h + spatiu)
		bloc_h = vid_h + eticheta
		vx = cx + (cel_l - vid_l) // 2
		vy = cy + (cel_h - bloc_h) // 2
		rez.append({
			"video": (vx, vy, vid_l, vid_h),
			"eticheta": (vx, vy + vid_h, vid_l, eticheta),
			"chenar": (vx - chenar, vy - chenar, vid_l + 2 * chenar, bloc_h + 2 * chenar),
		})
	return rez


def dreptunghiDecupare(video, latime_ecran, latime_captura=LATIME_COMPUS):
	"""cell rectangle in the composed capture (width latime_captura): (left, top, right, bottom) for PIL"""
	f = float(latime_captura) / max(1, latime_ecran)
	x, y, l, h = video
	return (int(x * f), int(y * f), int((x + l) * f), int((y + h) * f))


def interogareTransponder(namespace, tsid, onid):
	"""reference list with TV channels of the transponder (same format as "Current Transponder" from ChannelSelection)"""
	return "1:7:1:0:0:0:0:0:0:0:(channelID == %08x%04x%04x) && %s ORDER BY name" % (
		namespace & 0xffffffff, tsid & 0xffff, onid & 0xffff, SERVICE_TYPES_TV)


def campuriTransponder(ref_text):
	"""(namespace, tsid, onid) from a DVB channel reference (fields 7, 5, 6, hex), or None (file, IPTV, empty)"""
	campuri = (ref_text or "").split(":")
	if len(campuri) < 10 or campuri[0] != "1":
		return None
	if len(campuri) > 10 and campuri[10].strip():
		return None   # file or network stream
	try:
		ns, tsid, onid = int(campuri[6], 16), int(campuri[4], 16), int(campuri[5], 16)
	except ValueError:
		return None
	if ns == 0 and tsid == 0 and onid == 0:
		return None
	return ns, tsid, onid


def eTv(ref_text):
	campuri = (ref_text or "").split(":")
	return len(campuri) > 2 and campuri[2].upper() in TIPURI_TV


def curata(ref_text):
	"""reference without name (first 10 fields + ':'), as expected by playService and the web interface"""
	campuri = (ref_text or "").split(":")
	return ":".join(campuri[:10]) + ":" if len(campuri) >= 10 else ref_text


def metodaPozeiDoi(exista=os.path.exists):
	"""how the second video window snapshot is taken: "composed" (HiSilicon: composed display capture, with PiP window
	in place, cropped; grab -i is ignored there, measured on SF8008 and read in aio-grab source: getvideo_hisi
	does not use the index) or None (Broadcom and others: full capture puts only decoder 0 over OSD; getvideo2 reads
	/dev/dvb/adapter0/video1 with -i 1 on 7376/7444/7252S/7278 chips, but untested on a Vu+, so unused). Without
	a method, snapshots come only from decoder 0 (round at opening)."""
	return "compus" if exista("/proc/msp") or exista("/proc/hisi") else None


def aDouaFereastra(numar_decodoare, exista=os.path.exists):
	"""True when the board can show a second live image: a second decoder and its window (/proc/stb/vmpeg/1).
	On SF8008 there are 5 video devices, but only 2 windows, so never setTarget(2+)."""
	return (numar_decodoare or 1) > 1 and exista("/proc/stb/vmpeg/1")


def fereastraDoiActiva(text):
	"""HiSilicon: True when /proc/msp/win0101 says the second window shows an image ("Enable : True"). On Octagon SF8008
	(14.11.2026) it remained "Enable: False" with PiP on: then no capture is made (it would result in a black rectangle)."""
	for rand in (text or "").splitlines():
		if rand.strip().startswith("Enable"):
			return rand.split("|")[0].split(":", 1)[-1].strip().lower() == "true"
	return False


# ---------------------------------------------------------------- setting (without UsageConfig: done on demand)

def initConfig():
	from Components.config import config, ConfigSelection, ConfigSubsection
	if not hasattr(config.usage, "hds_mozaic_asezare"):
		config.usage.hds_mozaic_asezare = ConfigSelection(default=str(IMPLICIT),
			choices=[(str(a), str(a)) for a in ALEGERI])
	return config.usage.hds_mozaic_asezare


def asezareAleasa():
	try:
		return int(initConfig().value)
	except Exception:
		return IMPLICIT


def tineMinteAsezarea(a):
	if a not in ALEGERI:
		return
	c = initConfig()
	c.value = str(a)
	c.save()
	try:
		from Components.config import configfile
		configfile.save()
	except Exception:
		pass


# ---------------------------------------------------------------- effects (on receiver)

def canaleTransponder(ref_text):
	"""[(clean reference, name)] of TV channels on the ref_text channel's transponder, in name order"""
	tp = campuriTransponder(ref_text)
	if tp is None:
		return []
	from enigma import eServiceCenter, eServiceReference
	lista = eServiceCenter.getInstance().list(eServiceReference(interogareTransponder(*tp)))
	if lista is None:
		return []
	rez, vazute = [], set()
	for ref, nume in (lista.getContent("SN", True) or []):
		r = curata(ref)
		if r in vazute or not eTv(r):
			continue
		vazute.add(r)
		rez.append((r, (nume or "").replace("\x86", "").replace("\x87", "")))
	return rez


def criptat(ref_text):
	"""True when lamedb knows the channel is encrypted, or when it cannot be determined. The second window starts ONLY unencrypted
	channels: on Octagon (Sky, 14.11.2026), a second encrypted channel took the decryption and the image with sound went black."""
	try:
		from enigma import eDVBDB, eServiceReference
		return bool(eDVBDB.getInstance().isCrypted(eServiceReference(ref_text)))
	except Exception:
		return True


def aDouaFereastraArata(cale="/proc/msp/win0101"):
	"""on HiSilicon: does the second window have an image now? (on other boards: True, cannot be read)"""
	if not os.path.exists(cale):
		return True
	try:
		with open(cale) as f:
			return fereastraDoiActiva(f.read(2048))
	except OSError:
		return True


def emisiuneaDeAcum(ref_text):
	try:
		from enigma import eEPGCache, eServiceReference
		ev = eEPGCache.getInstance().lookupEventTime(eServiceReference(ref_text), -1)
		return ev.getEventName() if ev else ""
	except Exception:
		return ""


def calePoza(ref_text):
	"""path of the channel snapshot in the shared folder with HdsUltimaImagine, or None"""
	from Components import HdsUltimaImagine as U
	k = U.cheie(ref_text)
	return U.calePoza(k) if k else None


def pozaExista(ref_text):
	cale = calePoza(ref_text)
	try:
		return bool(cale) and os.path.getsize(cale) >= MIN_OCTETI
	except OSError:
		return False


def _pastreaza(tmp, ref_text):
	"""move temporary snapshot to channel location if not nearly empty; folder cleanup like HdsUltimaImagine"""
	from Components import HdsUltimaImagine as U
	cale = calePoza(ref_text)
	try:
		if cale and os.path.getsize(tmp) >= MIN_OCTETI:
			os.replace(tmp, cale)
			try:
				intrari = [(n, os.path.getsize(os.path.join(U.DOSAR, n)), os.path.getmtime(os.path.join(U.DOSAR, n)))
					for n in os.listdir(U.DOSAR) if n.endswith(".jpg") and not n.startswith(".")]
				for n in U.deSters(intrari):
					os.remove(os.path.join(U.DOSAR, n))
			except OSError:
				pass
			return True
	except OSError:
		pass
	try:
		os.remove(tmp)
	except OSError:
		pass
	return False


def pozaDecodor0(ref_text, timp_max=8):
	"""on a thread: grab -v (decoder 0, channel with sound) -> channel snapshot; True if saved"""
	import subprocess
	from Components import HdsUltimaImagine as U
	os.makedirs(U.DOSAR, exist_ok=True)
	tmp = os.path.join(U.DOSAR, ".moz0.jpg")
	try:
		subprocess.run(["grab", "-v", "-q", "-j", str(U.CALITATE), "-r", str(U.LATIME), tmp],
			stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timp_max)
	except Exception:
		return False
	return _pastreaza(tmp, ref_text)


def pozaFereastraDoi(ref_text, video, latime_ecran, metoda=None, timp_max=8):
	"""on a thread: snapshot of the second video window (`video` rectangle in interface pixels); True if saved"""
	import subprocess
	from Components import HdsUltimaImagine as U
	os.makedirs(U.DOSAR, exist_ok=True)
	tmp = os.path.join(U.DOSAR, ".moz1.jpg")
	metoda = metoda or metodaPozeiDoi()
	if metoda is None:
		return False
	try:
		if metoda == "dispozitiv":
			subprocess.run(["grab", "-v", "-i", "1", "-q", "-j", str(U.CALITATE), "-r", str(U.LATIME), tmp],
				stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timp_max)
		else:
			compus = os.path.join(U.DOSAR, ".moz-compus.jpg")
			subprocess.run(["grab", "-q", "-j", "90", "-r", str(LATIME_COMPUS), compus],
				stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timp_max)
			try:
				from PIL import Image
			except ImportError:
				return False
			try:
				with Image.open(compus) as im:
					im.crop(dreptunghiDecupare(video, latime_ecran)).convert("RGB").save(tmp, "JPEG", quality=CALITATE)
			finally:
				try:
					os.remove(compus)
				except OSError:
					pass
	except Exception:
		return False
	return _pastreaza(tmp, ref_text)
